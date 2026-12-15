// emitir_seats.js — READ-ONLY: lê HoldemManager._playerDataList e emite, por mesa,
// o mapa assento -> {uid, nick, stack}. O Python grava logs/live_seats.json.
// Offsets descobertos por recon (HoldemPlayerData: _seatId@24 _uid@32 _name@40
// _handChips@104 _isSittingOut@252; HoldemManager: _gameid@272 _playerDataList@576).
'use strict';
const MOD='GameAssembly.dll', NS='PP.PPPoker', CLS='AppProtocol';
const PS=Process.pointerSize;
// handlers que carregam/atualizam o HoldemManager (do recon):
const HOOK=['OnEnterRoomRSP'];   // choke UNIVERSAL: entrega todas as msgs, incl. HoldemManager
function cstr(p){try{return p.isNull()?'':p.readCString();}catch(e){return '';}}
function u16(p){ try{ if(p.isNull())return null; const len=p.add(0x10).readS32(); if(len<0||len>200)return null; return p.add(0x14).readUtf16String(len);}catch(e){return null;} }
let _M=null; function exp(x){if(!_M)_M=Process.getModuleByName(MOD);return _M.getExportByName(x);}
function nf(x,r,a){return new NativeFunction(exp(x),r,a);}
function main(){
  const il={
    domain_get:nf('il2cpp_domain_get','pointer',[]), thread_attach:nf('il2cpp_thread_attach','pointer',['pointer']),
    domain_get_assemblies:nf('il2cpp_domain_get_assemblies','pointer',['pointer','pointer']),
    assembly_get_image:nf('il2cpp_assembly_get_image','pointer',['pointer']), image_get_name:nf('il2cpp_image_get_name','pointer',['pointer']),
    class_from_name:nf('il2cpp_class_from_name','pointer',['pointer','pointer','pointer']),
    class_get_method_from_name:nf('il2cpp_class_get_method_from_name','pointer',['pointer','pointer','int']),
    class_get_name:nf('il2cpp_class_get_name','pointer',['pointer']), object_get_class:nf('il2cpp_object_get_class','pointer',['pointer']),
    class_get_fields:nf('il2cpp_class_get_fields','pointer',['pointer','pointer']),
    field_get_name:nf('il2cpp_field_get_name','pointer',['pointer']), field_get_offset:nf('il2cpp_field_get_offset','uint32',['pointer']),
    field_get_type:nf('il2cpp_field_get_type','pointer',['pointer']), type_get_type:nf('il2cpp_type_get_type','int',['pointer']),
    field_get_flags:nf('il2cpp_field_get_flags','int',['pointer']),
    field_static_get_value:nf('il2cpp_field_static_get_value','void',['pointer','pointer']),
    class_get_parent:nf('il2cpp_class_get_parent','pointer',['pointer']),
  };
  const d=il.domain_get(); il.thread_attach(d);
  const sp=Memory.alloc(PS); const arr=il.domain_get_assemblies(d,sp); const cnt=sp.readU64().toNumber();
  let img=ptr(0);
  for(let a=0;a<cnt;a++){ const im=il.assembly_get_image(arr.add(a*PS).readPointer());
    if(cstr(il.image_get_name(im)).toLowerCase().indexOf('pppoker')>=0){ img=im; break; } }
  const klass=il.class_from_name(img, Memory.allocUtf8String(NS), Memory.allocUtf8String(CLS));
  const clsName=(o)=>{ try{ return o.isNull()?'null':cstr(il.class_get_name(il.object_get_class(o))); }catch(e){ return '?'; } };
  const offCache={};
  function offs(obj){ const cn=clsName(obj); if(offCache[cn])return offCache[cn];
    const k=il.object_get_class(obj); const it=Memory.alloc(PS); it.writePointer(ptr(0));
    const m={}; let f; while(!(f=il.class_get_fields(k,it)).isNull()){ m[cstr(il.field_get_name(f))]=il.field_get_offset(f); } offCache[cn]=m; return m; }
  function geti(obj,name){ const o=offs(obj); return o[name]!==undefined?obj.add(o[name]).readS32():null; }
  function getp(obj,name){ const o=offs(obj); return o[name]!==undefined?obj.add(o[name]).readPointer():ptr(0); }
  // BOUNTY (PKO): acha campos por NOME na msg MTT/premio (reflexao). So nomes com
  // 'bounty' sao CONFIAVEIS; reward/prize/ko ficam como CANDIDATOS p/ calibrar ao vivo.
  // So leitura de S32 em offsets (seguro). ADITIVO: nunca afeta o caminho dos assentos.
  function scanBounty(obj){ try{ if(!obj||obj.isNull())return null; const o=offs(obj);
    const b={}, oth={};
    for(const nm in o){ let v=null;
      if(/bounty/i.test(nm)){ try{ v=obj.add(o[nm]).readS32(); }catch(e){} if(v!==null)b[nm]=v; }
      else if(/reward|bonus|knock|prize|premi/i.test(nm)){ try{ v=obj.add(o[nm]).readS32(); }catch(e){} if(v!==null)oth[nm]=v; } }
    if(!Object.keys(b).length && !Object.keys(oth).length)return null;
    return {bounty:b, other:oth}; }catch(e){ return null; } }
  function items(list){ try{ if(list.isNull())return []; const n=list.add(0x18).readS32(); const a=list.add(0x10).readPointer();
    const out=[]; if(!a.isNull()&&n>0&&n<64){ for(let i=0;i<Math.min(n,9);i++){ const p=a.add(0x20+i*PS).readPointer(); if(!p.isNull())out.push(p); } } return out; }catch(e){ return []; } }
  // List<int> (cartas): backing array guarda int32 inline a partir de +0x20
  function intitems(list){ try{ if(list.isNull())return []; const n=list.add(0x18).readS32(); const a=list.add(0x10).readPointer();
    const out=[]; if(!a.isNull()&&n>0&&n<16){ for(let i=0;i<n;i++){ out.push(a.add(0x20+i*4).readS32()); } } return out; }catch(e){ return []; } }
  // --- CAPTURA ROBUSTA do HoldemManager (sem depender de entrar na mesa) ---
  // reffields: campos de REFERENCIA (class/object/genericinst) de uma classe. SO
  // referencia -> nunca lemos value-type como ponteiro (zero deref de lixo = zero
  // risco de crash no PPPoker). Cache por classe.
  const refCache={};
  function reffields(obj){ const cn=clsName(obj); if(refCache[cn])return refCache[cn];
    const k=il.object_get_class(obj); const it=Memory.alloc(PS); it.writePointer(ptr(0));
    const out=[]; let f;
    while(!(f=il.class_get_fields(k,it)).isNull()){
      try{ const te=il.type_get_type(il.field_get_type(f))&0xff;
        if(te===0x12||te===0x1c||te===0x15){ out.push({name:cstr(il.field_get_name(f)), off:il.field_get_offset(f)}); }
      }catch(e){}
    }
    refCache[cn]=out; return out; }
  function isHM(p){ try{ if(!p||p.isNull())return false; const c=il.object_get_class(p); return !c.isNull()&&cstr(il.class_get_name(c))==='HoldemManager'; }catch(e){ return false; } }
  // Acha o HoldemManager a partir de um objeto raiz (this/dispatcher ou mensagem),
  // andando SO por campos de referencia. depth limita a recursao; a 2a passada so
  // entra em campos cujo NOME sugere manager (barato e seguro).
  // hero presente = algum assento com 2 cartas validas (so o hero fica face-up).
  function heroCards(hm){ try{ const its=items(getp(hm,'_playerDataList'));
    for(const pd of its){ const c=intitems(getp(pd,'_handCardsCode')); let v=0;
      for(const x of c){ const r=x&0xff; if(r>=2&&r<=14)v++; } if(v>=2)return true; } return false; }catch(e){ return false; } }
  function dealtCount(hm){ try{ const its=items(getp(hm,'_playerDataList')); let n=0;
    for(const pd of its){ if(geti(pd,'_hasCard'))n++; } return n; }catch(e){ return 0; } }
  // uid do HERO lido do HoldemManager, SE o HM expoe um campo com esse sentido. Resolvido por NOME
  // (nunca offset chutado): procura _myUid/_selfUid/_ownUid/_heroUid etc.; le S32 (mesmo tipo do _uid
  // dos players, lido com geti). Fonte confiavel do hero SEM cartas, casada ao assento pelo uid. Se o
  // HM nao tiver tal campo (a confirmar ao vivo), retorna null e caimos no CACHE por mesa. ADITIVO/seguro.
  const _heroUidName={};
  function heroUid(hm){ try{ const cn=clsName(hm);
    if(_heroUidName[cn]===undefined){ const o=offs(hm); let nm=null;
      for(const k in o){ if(/^_?(my|self|own|hero)_?uid$/i.test(k)){ nm=k; break; } }
      _heroUidName[cn]=nm; }
    const nm=_heroUidName[cn]; if(!nm)return null;
    const v=geti(hm,nm); return (v!==null && v>0)?v:null; }catch(e){ return null; } }
  // coleta HoldemManagers alcancaveis (so campos de referencia, bounded).
  function collectHM(obj, depth, acc){ try{
    if(!obj||obj.isNull()||acc.length>=12)return;
    if(isHM(obj)){ acc.push(obj); return; }
    if(depth<=0)return;
    const fs=reffields(obj);
    for(const fd of fs){ let p; try{ p=obj.add(fd.off).readPointer(); }catch(e){ continue; } if(p.isNull())continue;
      if(isHM(p)){ acc.push(p); continue; }
      if(depth>1 && /manager|game|room|holdem|table|ctrl|logic|module|scene|current|active|list/i.test(fd.name)){
        collectHM(p, depth-1, acc); } }
  }catch(e){} }
  // melhor HM = o da MESA ATIVA: prefere com HERO (2 cartas), senao mais dealt.
  function bestHM(self, m){ const acc=[]; collectHM(self,3,acc); collectHM(m,2,acc);
    let best=null, score=-1;
    for(const hm of acc){ try{ trackHM(hm); }catch(e){}   // multi-mesa: guarda TODA mesa alcancada (p/ refrescar a VEZ dela)
      const s=(heroCards(hm)?1000:0)+dealtCount(hm); if(s>score){ score=s; best=hm; } }
    return best; }
  // SINGLETON ESTATICO do HoldemManager (fix 24/11): o AppProtocol nao segura o HM (medido: alcancavel=
  // NENHUM). O HM eh um singleton -> acha a CLASSE por nome e le o campo ESTATICO self-type (Instance).
  // Independe de hook/mensagem. Seguro: so campos de REFERENCIA (nunca deref de value-type).
  function findHMClass(){ for(const ns of ['PP.PPPoker','PP.PPPoker.Holdem','PPPoker','Holdem','PP','']){
    try{ const k=il.class_from_name(img, Memory.allocUtf8String(ns), Memory.allocUtf8String('HoldemManager'));
      if(!k.isNull()) return k; }catch(e){} } return ptr(0); }
  let _hmStaticLog=false;
  function findHMStatic(){ try{ let k=findHMClass();
    if(k.isNull()){ if(!_hmStaticLog){_hmStaticLog=true;console.log('[diag] HM class NAO achada por nome');} return null; }
    // sobe pela hierarquia: o padrao Singleton<HoldemManager> guarda o _instance na classe-BASE.
    for(let depth=0; depth<5 && !k.isNull(); depth++){
      const it=Memory.alloc(PS); it.writePointer(ptr(0)); let f;
      while(!(f=il.class_get_fields(k,it)).isNull()){ try{
        if(!(il.field_get_flags(f) & 0x10)) continue;                            // 0x10 = STATIC
        const te=il.type_get_type(il.field_get_type(f))&0xff;
        if(te!==0x12 && te!==0x1c && te!==0x15) continue;                        // so referencia (seguro)
        const out=Memory.alloc(PS); il.field_static_get_value(f, out); const v=out.readPointer();
        if(!v.isNull() && isHM(v)){ if(!_hmStaticLog){_hmStaticLog=true;
          console.log('[diag] HM singleton: campo estatico '+cstr(il.field_get_name(f))+' @ '+clsName(v));} return v; }
      }catch(e){} }
      try{ k=il.class_get_parent(k); }catch(e){ break; }
    }
    if(!_hmStaticLog){_hmStaticLog=true;console.log('[diag] HM class OK mas sem static self-type (nem nas bases)');}
    return null;
  }catch(e){ return null; } }

  // --- BOARD (RoundStartBRC.board_) + carry do POTE: ADITIVO, nunca quebra assentos ---
  let _board=[], _stage=0, _potCarried=0, _lastBetSum=0, _curGame='', _dumpedHM=false, _diagDumped=false, _dumpedTurn=false;
  let _mttRank=null, _dumpedMtt=false;   // rank/prêmio MTT (MttMyRankInfoBRC) p/ o painel de sessão multiplataforma
  // CACHE do heroSeat APRENDIDO POR CARTAS, por MESA (chave=ref=roomid, ESTAVEL entre maos; o gameid
  // muda a cada mao, o ref nao). Guarda {seat, uid} -> fonte confiavel do assento do hero SEM cartas
  // (entre maos / antes de receber), no lugar do _seatNum cru que vinha ERRADO (=6) no multi-mesa.
  // Fix leak heroseat 26/11 [[nvt-click-so-na-vez-henrique]]. POR MESA (combina com o _hmByRef por mesa).
  const _heroByTable={};
  // DIAG-UID (Camille 15/12): bounded p/ provar a divergência seat-por-uid x seat-por-cartas.
  const _dumpedUidByTable={};
  const _dumpedUidSdByTable={};  // v2: 1x/mesa no SHOWDOWN (>=2 card-holders) = o momento do mis-seat.
  const _heroHoleByTable={};     // v3: hole cards AUTORITATIVAS do hero por mesa (da MultipleTableHoleCardRSP).
  function fieldsOf(obj){ try{ const k=il.object_get_class(obj); const it=Memory.alloc(PS); it.writePointer(ptr(0));
    const m=[]; let f; while(!(f=il.class_get_fields(k,it)).isNull()){ m.push([cstr(il.field_get_name(f)), il.field_get_offset(f)]); } return m; }catch(e){ return []; } }
  function offByName(obj,name){ for(const fo of fieldsOf(obj)){ if(fo[0]===name) return fo[1]; } return -1; }
  function readBoardRF(rf){ try{ if(rf.isNull())return []; let cntOff=-1,arrOff=-1;
    for(const fo of fieldsOf(rf)){ if(/count/i.test(fo[0]))cntOff=fo[1]; if(/array|^items$/i.test(fo[0]))arrOff=fo[1]; }
    if(arrOff<0)return []; const a=rf.add(arrOff).readPointer(); if(a.isNull())return [];
    let n=cntOff>=0?rf.add(cntOff).readS32():a.add(0x18).readS32(); if(n<0||n>7)return [];
    const out=[]; for(let i=0;i<n;i++){ out.push(a.add(0x20+i*4).readS32()); } return out; }catch(e){ return []; } }

  function snapshot(hm){ try{
    if(hm.isNull()||clsName(hm)!=='HoldemManager')return;
    const gameid=u16(getp(hm,'_gameid'))||''; const ref=(gameid.split('-')[1])||gameid||'?';
    // MULTI-MESA (fix 26/11): a mesa ATIVA (board owner) = lastHM. board/pote/carry sao ESTADO
    // GLOBAL por-mesa-ativa -> so valem p/ ela; as OUTRAS mesas saem SEM board (pre-flop; pos=OCR),
    // mas com a VEZ/assentos FRESCOS do HM PROPRIO delas (nunca mais congela a 2a mesa).
    let _actG=''; try{ if(lastHM&&!lastHM.isNull()) _actG=u16(getp(lastHM,'_gameid'))||''; }catch(e){}
    const isActive = !!(gameid && gameid===_actG);
    const pl=getp(hm,'_playerDataList'); const its=items(pl); if(!its.length)return;
    const players=[]; its.forEach(pd=>{ const uid=geti(pd,'_uid'); if(!uid)return;
      players.push({seat:geti(pd,'_seatId'), uid:uid, name:(u16(getp(pd,'_name'))||'').trim(),
                    stack:geti(pd,'_handChips'), sit:geti(pd,'_isSittingOut'),
                    // --- estado completo p/ percepcao (pre-flop): aposta, acao, cartas ---
                    bet:geti(pd,'_betChips'), act:geti(pd,'_actionType'),
                    hascard:geti(pd,'_hasCard'), cards:intitems(getp(pd,'_handCardsCode'))}); });
    if(!players.length)return;
    // POS-FLOP por MEMORIA (Eduardo 19/11): to_call EXATO (derivado dos betChips ja lidos)
    // + pote (derivado: carry entre ruas + bets da rua) + board (RoundStartBRC cacheado).
    let maxbet=0, betsum=0, herobet=0, heroSeat=null;
    players.forEach(p=>{ const bb=(typeof p.bet==='number'?p.bet:0); if(bb>maxbet)maxbet=bb; betsum+=bb;
      if(p.hascard && (p.cards||[]).filter(function(x){var r=x&0xff;return r>=2&&r<=14;}).length>=2){ herobet=bb; heroSeat=p.seat; } });
    // FONTE do heroSeat SEM cartas (FIX leak 26/11): as cartas do hero chegam no MultipleTableHoleCardRSP
    // (msg separada), nem sempre no _handCardsCode por assento -> a deteccao por cartas falha (heroSeat=null)
    // entre maos / antes de receber. O fallback ANTIGO usava _seatNum CRU, que vinha ERRADO (=6 nas DUAS
    // mesas no multi-mesa) -> poluia binding/HUD. Agora, por ORDEM de confianca e sem NUNCA chutar 6:
    //   (1) cartas face-up  [ja resolvido acima: ACERTA quando o hero tem cartas]
    //   (2) uid do hero (campo _my*uid do HM, se existir) casado ao assento ATUAL   [confirmar ao vivo]
    //   (3) CACHE por MESA (ref=roomid) do assento aprendido por cartas, re-casado pelo uid (segue o hero
    //       se o assento mudar no rebalance)                                          [robusto entre maos]
    //   (4) DESCONHECIDO (heroSeat=null) -> NAO emite assento confiante errado (LEI: na duvida NAO e a vez).
    // heroseat_src expoe a fonte escolhida p/ validar ao vivo.
    let heroSrc = (heroSeat!==null) ? 'cards' : null;
    // (1->cache) aprende por cartas: alimenta o cache POR MESA (uid+seat). ref e estavel por mesa (vs gameid).
    if(heroSeat!==null){ const hp=players.filter(function(p){return p.seat===heroSeat;})[0];
      _heroByTable[ref]={seat:heroSeat, uid:(hp?hp.uid:null), ts:Date.now()}; }
    // (2) uid do hero exposto pelo HM (se houver): casa ao assento ATUAL pelo uid.
    if(heroSeat===null){ const hu=heroUid(hm);
      if(hu!==null){ const hp=players.filter(function(p){return p.uid===hu;})[0];
        if(hp){ heroSeat=hp.seat; herobet=(typeof hp.bet==='number'?hp.bet:herobet); heroSrc='myuid';
          _heroByTable[ref]={seat:heroSeat, uid:hu, ts:Date.now()}; } } }
    // (3) CACHE por mesa: re-casa pelo uid (segue o hero mesmo se o assento mudou); senao pelo assento.
    if(heroSeat===null){ const hc=_heroByTable[ref];
      if(hc){ let hp=(hc.uid!=null)?players.filter(function(p){return p.uid===hc.uid;})[0]:null;
        if(hp){ heroSeat=hp.seat; herobet=(typeof hp.bet==='number'?hp.bet:herobet); heroSrc='cache_uid'; }
        else { const hs=players.filter(function(p){return p.seat===hc.seat;})[0];
          if(hs){ heroSeat=hc.seat; herobet=(typeof hs.bet==='number'?hs.bet:herobet); heroSrc='cache_seat'; } } } }
    // (4) sem fonte confiavel -> heroSeat permanece null (desconhecido). _seatNum cru so vai ao debug.
    const _rawSeatNum=geti(hm,'_seatNum');
    // === DIAG-UID v2 (Camille 15/12) — MEDIÇÃO READ-ONLY, NÃO altera heroSeat emitido. ===
    // (A) 1x/mesa: candidatos *uid* do HM + near-list DECODIFICADA (lead do hero sem campo self-uid).
    // (B) 1x/mesa no SHOWDOWN (>=2 card-holders): a prova do mis-seat por cartas.
    try{
      let _seatByCards=null, _nCards=0;
      players.forEach(function(p){ if(p.hascard && (p.cards||[]).filter(function(x){var r=x&0xff;return r>=2&&r<=14;}).length>=2){ _seatByCards=p.seat; _nCards++; } });
      // (REMOVIDO 15/12) leitura de _nearPlayerUidList por tick: deu [] sempre E é deref de ponteiro
      // inseguro no hot path -> candidato nº1 do fatal error do PPPoker. Near-list descartado como lead.
      const _hu=heroUid(hm); const _huName=_heroUidName[clsName(hm)]||null;
      let _seatByUid=null; if(_hu!==null){ const _hp=players.filter(function(p){return p.uid===_hu;})[0]; if(_hp)_seatByUid=_hp.seat; }
      // seat_por_holecard: assento cujas cartas == hole cards AUTORITATIVAS do hero (a prova e o fix).
      const _hole=_heroHoleByTable[ref]||null; const _hk=(_hole&&_hole.length>=2)?_hole.slice().sort(function(a,b){return a-b;}).join(','):null;
      let _seatByHole=null; if(_hk){ players.forEach(function(p){ const pc=(p.cards||[]); if(pc.length>=2 && pc.slice().sort(function(a,b){return a-b;}).join(',')===_hk){ _seatByHole=p.seat; } }); }
      if(_nCards>=1 && !_dumpedUidByTable[ref]){ _dumpedUidByTable[ref]=true;  // só dispara COM hero em mão (dado útil)
        const _o=offs(hm); const _cands=[];
        for(const k in _o){ if(/uid/i.test(k)){ let v=null; try{v=geti(hm,k);}catch(e){} _cands.push(k+'='+v); } }
        console.log('[emit] UID-DIAG mesa '+ref+': heroUid='+_hu+' campo='+_huName
          +' | seat_por_holecard='+_seatByHole+' seat_por_cartas='+_seatByCards+' seat_por_uid='+_seatByUid
          +' heroseat_emitido='+heroSeat+' src='+heroSrc+' | nCards='+_nCards+' hole='+JSON.stringify(_hole)
          +' | cands_uid=['+_cands.join(',')+']'); }
      if(_nCards>=2 && !_dumpedUidSdByTable[ref]){ _dumpedUidSdByTable[ref]=true;
        const _div=(_seatByHole!==null && _seatByCards!==null && _seatByHole!==_seatByCards);
        console.log('[emit] UID-DIAG-SD mesa '+ref+' (SHOWDOWN nCards='+_nCards+'): seat_por_holecard='+_seatByHole
          +' seat_por_cartas='+_seatByCards+' heroseat_emitido='+heroSeat+' src='+heroSrc
          +' hole='+JSON.stringify(_hole)+' | DIVERGE_holecard_x_cartas='+_div); }
    }catch(e){}
    if(isActive) _lastBetSum=betsum;   // carry do pote e da mesa ATIVA (nao deixa outra mesa sujar)
    // VEZ do heroi (ADITIVO, anti-crossing): assento que DEVE agir == assento do hero?
    // O nome exato do campo no HoldemManager varia; tenta candidatos (geti=null se nao existe,
    // seguro) e o debug unico abaixo revela o nome real ao vivo p/ afinar a lista.
    if(!_dumpedHM){ _dumpedHM=true; try{ const o=offs(hm);
      const cand=Object.keys(o).filter(function(k){return /seat|act|op|turn|cur|now/i.test(k);});
      console.log('[emit] HM campos(seat/act/op/turn/cur/now): '+cand.join(',')); }catch(e){} }
    // VALORES CRUS dos candidatos de VEZ (diagnostico) — revelam ao vivo QUAL campo vira a vez do hero.
    const _rawNowTurn=geti(hm,'_nowTurnActionSeatId');
    const _myMax=geti(hm,'_myMaxBetRaiseChips'), _myMin=geti(hm,'_myMinBetRaiseChips');
    const _myTurnTs=geti(hm,'_myActionTurnStartTimeStamp'), _leftT=geti(hm,'_currentActionLeftTime');
    const _endTs=geti(hm,'_currentActionEndTimeStamp'), _myPre=geti(hm,'_myPreActionType');
    let actSeat=null;
    // _nowTurnActionSeatId = o campo REAL do HM (do dump) = assento que DEVE AGIR. Estava faltando na lista;
    // mesmo com ele, geti pode vir -1/null (filtrado por v>=0). Lista EXPANDIDA de variantes por versao.
    ['_nowTurnActionSeatId','_nowActionSeat','_nowOperateSeat','_curActionSeat','_nowActSeat','_operateSeat','_curOpSeat',
     '_actionSeat','_activeSeat','_nowOpSeat','_curOperateSeat','_nowTurnSeat','_curTurnSeat','_turnSeat','_nowTurnSeatId',
     '_actionSeatId','_curActionSeatId','_operateSeatId','_nowActionSeatId'].forEach(function(nm){
       if(actSeat===null){ const v=geti(hm,nm); if(v!==null && v>=0) actSeat=v; } });
    // VEZ do hero: actseat==heroseat se o actseat RESOLVER (forte); SENAO fallback HERO-ESPECIFICO (best-
    // effort, FLAGGED src='fallback'): _myActionTurnStartTimeStamp (inicio do turno DO HERO) ou as opcoes de
    // aposta do hero (_myMin/_myMax) > 0 = o jogo esta pedindo acao ao hero. CONFIRMAR pelo log VEZ-DIAG;
    // enquanto 'fallback', a re-validacao no clique + a barra de botoes on-screen sao a rede final.
    let heroTurn, _hts;
    if(actSeat!==null && heroSeat!==null){ heroTurn=(actSeat===heroSeat); _hts='actseat'; }
    else {
      // FALLBACK CONSERVADOR (LEI: na dúvida NÃO é a vez). Só _myActionTurnStartTimeStamp (início do turno
      // DO HERO) — o sinal mais hero-específico; _myMin/_myMax são evitados (podem ficar setados fora da
      // vez = falso-positivo = agir cedo, o bug). Provisório até o VEZ-DIAG revelar o campo de actseat.
      heroTurn=(heroSeat!==null && _myTurnTs!==null && _myTurnTs>0); _hts='fallback_myTurnTs';
    }
    // DIAG bounded: 1x por mao, num momento de DECISAO (actseat ou timer de acao ou heroTurn) -> mostra os
    // valores crus p/ afinar a fonte da VEZ. (reset de _dumpedTurn no gameid novo, abaixo.)
    if(!_dumpedTurn && heroSeat!==null && (actSeat!==null || (_leftT!==null&&_leftT>0) || heroTurn)){ _dumpedTurn=true;
      console.log('[emit] VEZ-DIAG mesa '+ref+': heroSeat='+heroSeat+' actSeat='+actSeat+' heroTurn='+heroTurn+' src='+_hts
        +' | _nowTurnActionSeatId='+_rawNowTurn+' _myMin='+_myMin+' _myMax='+_myMax+' _myTurnTs='+_myTurnTs
        +' _leftT='+_leftT+' _endTs='+_endTs+' _myPre='+_myPre
        +' | acts='+players.map(function(p){return p.seat+':'+p.act;}).join(',')); }
    if(isActive && gameid && gameid!==_curGame){ _curGame=gameid; _potCarried=0; _board=[]; _stage=0; _dumpedTurn=false; }  // nova mao (so na mesa ATIVA; re-arma o VEZ-DIAG)
    const tocall=Math.max(0, maxbet-herobet);
    const pot=isActive?(_potCarried+betsum):betsum;   // pote derivado so vale p/ a mesa ATIVA
    // nivel-mesa: dealer/SB/BB (posicoes) + blind (bb = 2*sb) + board/stage/to_call/pote
    const table={dealer:geti(hm,'_nowDealerSeat'), sbseat:geti(hm,'_nowSmallBlindSeat'),
                 bbseat:geti(hm,'_nowBigBlindSeat'), sb:geti(hm,'_smallBlind'),
                 minraise:geti(hm,'_myMinBetRaiseChips'), maxraise:geti(hm,'_myMaxBetRaiseChips'),
                 board:(isActive?_board.slice():[]), stage:(isActive?_stage:0), tocall:tocall, pot:pot,
                 actseat:actSeat, heroseat:heroSeat, heroseat_src:heroSrc, heroturn:heroTurn, heroturn_src:_hts,
                 // DIAG da VEZ no PROPRIO estado (pythonw descarta o stdout do VEZ-DIAG): na vez do hero,
                 // ver qual destes == heroseat (ou flag obvio) -> campo definitivo do actseat.
                 _turndbg:{nowTurn:_rawNowTurn, myMin:_myMin, myMax:_myMax, myTurnTs:_myTurnTs,
                           leftT:_leftT, endTs:_endTs, myPre:_myPre, seatNum:_rawSeatNum},
                 // RANK/PRÊMIO MTT (do MttMyRankInfoBRC) p/ o escritor de resultado do PPPoker
                 // (pppoker_results.rank_from_entry lê table.mtt). None até o 1º broadcast de rank.
                 mtt:_mttRank};
    send({t:'seats', ref:ref, room:(u16(getp(hm,'_roomName'))||''), table:table, players:players});
  }catch(e){ console.log('[emit] erro snap:', e); } }

  let lastHM=null, dbg=0;
  // FIX MULTI-MESA (26/11): a VEZ (actseat/nowTurn/heroTurn) de CADA mesa TEM que ser lida do
  // HoldemManager PROPRIO daquela mesa. ANTES so o lastHM (mesa ativa/focada) refrescava a cada 2s
  // -> a 2a mesa ficava com o snapshot CONGELADO (medido ao vivo: estado_mesa.json da 2a mesa com
  // ~1058s de atraso, actseat preso em 4). Agora guardamos o HM VIVO de cada mesa por gameid e o
  // intervalo re-le CADA um (VEZ/assentos frescos, do HM dela). [[nvt-click-so-na-vez-henrique]]
  const _hmByRef={};   // gameid -> ponteiro do HoldemManager VIVO daquela mesa (provenencia = msg viva, igual ao lastHM)
  function trackHM(hm){ try{ if(!hm||hm.isNull()||!isHM(hm))return; const g=u16(getp(hm,'_gameid'))||''; if(g)_hmByRef[g]=hm; }catch(e){} }
  HOOK.forEach(name=>{ const mi=il.class_get_method_from_name(klass, Memory.allocUtf8String(name), 2); if(mi.isNull()){console.log('[emit] (sem metodo '+name+')');return;}
    const addr=mi.readPointer(); if(addr.isNull())return;
    Interceptor.attach(addr,{ onEnter(args){ try{ const m=args[1], self=args[0]; const cn=clsName(m);
      if(dbg<50){ dbg++; console.log('[dbg] '+cn); }
      // MULTI-MESA: cartas do heroi por MESA (roomid) numa msg viva -> cacheia sem varrer memoria.
      // Estrutura (recon 22/11): items_@24 (lista de MultipleTableHoleCardItem{roomid_@28,
      // cards_@32 (RepeatedField int), hadHandSqueeze_@40}). ref = roomid (mesmo da emissao seats).
      if(cn==='MultipleTableHoleCardRSP'){ try{
        const items=m.add(24).readPointer();
        const icount=items.isNull()?0:items.add(24).readS32();
        const iarr=items.isNull()?ptr(0):items.add(16).readPointer();
        for(let i=0;i<icount&&i<16;i++){ const it=iarr.add(0x20+i*Process.pointerSize).readPointer();
          if(it.isNull())continue; const roomid=it.add(28).readS32();
          const crf=it.add(32).readPointer(); const cc=crf.isNull()?0:crf.add(24).readS32();
          const ca=crf.isNull()?ptr(0):crf.add(16).readPointer(); const cards=[];
          for(let j=0;j<cc&&j<4;j++){ try{ cards.push(ca.add(0x20+j*4).readS32()); }catch(e){} }
          if(cards.length){ _heroHoleByTable[(''+roomid)]=cards.slice(); send({t:'holecards', ref:(''+roomid), cards:cards}); } }
      }catch(e){ console.log('[emit] erro multihole:', e); } return; }
      // BOUNTY (aditivo e guardado): em msg MTT/premio, emite candidatos de bounty.
      try{ if(/mtt|bounty|reward|prize|premi/i.test(cn)){ const bo=scanBounty(m);
        if(bo){ const sb=(lastHM&&!lastHM.isNull())?geti(lastHM,'_smallBlind'):null;
          send({t:'bounty', cls:cn, bounty:bo.bounty, other:bo.other, sb:sb}); } } }catch(e){}
      // RANK/PRÊMIO MTT (percepção de RESULTADO p/ o painel de sessão): cacheia os campos do
      // MttMyRankInfoBRC (offsets conhecidos 17/11, resolvidos por NOME quando possível) -> expostos no
      // estado como table.mtt; pppoker_results monta a linha de resultado no bust. [[nvt-painel-multiplataforma-henrique]]
      try{ if(cn==='MttMyRankInfoBRC'){
        const rd=function(nm,fb){ let o=offByName(m,nm); if(o<0)o=fb; try{ return o>=0?m.add(o).readS32():null; }catch(e){ return null; } };
        _mttRank={ rank:rd('rank_',28), itm_player_num:rd('itmPlayerNum_',32),
                   total_player_num:rd('totalPlayerNum_',36), current_reward_ppcoins:rd('currentRewardPpcoins_',40),
                   alive_player_num:rd('alivePlayerNum_',64), ts:Date.now() };
        if(!_dumpedMtt){ _dumpedMtt=true; console.log('[emit] MTT rank resolvido: '+JSON.stringify(_mttRank)); }
      } }catch(e){}
      if(cn==='HoldemManager'){ lastHM=m; trackHM(m); snapshot(m); return; }
      // RASTREIA A MESA ATIVA: se nao temos HM OU o atual perdeu o hero (fim da mao /
      // trocou de mesa no rebalanceamento), re-escolhe o melhor HM (o do hero). Barato:
      // so re-busca quando o lastHM nao tem hero. Dispatcher fira em TODA msg.
      if(!lastHM || !heroCards(lastHM)){ const hm=bestHM(self,m);
        if(hm && hm!==lastHM && (heroCards(hm) || !lastHM)){
          lastHM=hm; trackHM(hm); console.log('[emit] HM da mesa ATIVA (hero='+heroCards(hm)+', dealt='+dealtCount(hm)+')'); snapshot(hm); } }
    }catch(e){ console.log('[emit] erro:', e); } }});
  });
  // BOARD (ADITIVO): hook em OnRoundStartBRC -> decodifica board_ (RepeatedField) e cacheia.
  // Carry do pote: ao começar FLOP/TURN/RIVER (stage>=2) as apostas da rua anterior foram
  // recolhidas -> entram no _potCarried. Nunca quebra os assentos (try/catch).
  try{ const mr=il.class_get_method_from_name(klass, Memory.allocUtf8String('OnRoundStartBRC'), 2);
    if(!mr.isNull()){ const ra=mr.readPointer(); if(!ra.isNull()){
      Interceptor.attach(ra,{ onEnter(args){ try{ const msg=args[1]; if(clsName(msg)!=='RoundStartBRC')return;
        const so=offByName(msg,'stage_'); const st=so>=0?msg.add(so).readS32():0;
        const bo=offByName(msg,'board_'); const rf=bo>=0?msg.add(bo).readPointer():ptr(0);
        const b=readBoardRF(rf);
        if(st>=2){ _potCarried += _lastBetSum; } else { _potCarried = 0; }
        _stage=st; _board=b;
        console.log('[emit] board stage='+st+' n='+b.length);
        // DIAGNÓSTICO 24/11 (seats mortos): dump ÚNICO do grafo a partir do self do board hook, p/ VER
        // onde o HoldemManager está alcançável (só campos de REFERÊNCIA = seguro). Mostra o caminho real.
        if(!_diagDumped){ _diagDumped=true; try{ const self=args[0];
          console.log('[diag] board self cls='+clsName(self)+' | msg cls='+clsName(msg));
          for(const fd of reffields(self)){ try{ const p=self.add(fd.off).readPointer();
            if(!p.isNull()) console.log('[diag]  self.'+fd.name+' -> '+clsName(p)); }catch(e){} }
          const acc=[]; (function walk(o,d,path){ if(!o||o.isNull()||acc.length>=25||d<0)return;
            if(isHM(o)){ acc.push(path); return; }
            for(const fd of reffields(o)){ try{ const p=o.add(fd.off).readPointer();
              if(!p.isNull()) walk(p,d-1,path+'.'+fd.name); }catch(e){} } })(self,5,'self');
          console.log('[diag] HoldemManager alcançável em: '+(acc.join(' | ')||'NENHUM caminho <=5'));
        }catch(e){ console.log('[diag] erro:', e); } }
        // FIX 24/11 (seats parados): OnEnterRoomRSP deixou de disparar (PPPoker mudou o dispatcher) ->
        // lastHM nunca era setado -> snapshot nunca rodava -> 0 seats (so board). Este hook
        // (OnRoundStartBRC) FUNCIONA -> acho o HoldemManager a partir DELE (bestHM, args[0]=dispatcher,
        // msg). Uma vez setado lastHM, o board + o setInterval(2s) voltam a emitir seats/to_call.
        if(!lastHM || !heroCards(lastHM)){ try{ let hm=bestHM(args[0], msg);
          if(!hm) hm=findHMStatic();                     // AppProtocol nao segura o HM -> singleton estatico
          if(hm && (heroCards(hm) || !lastHM)){ lastHM=hm; trackHM(hm);
            console.log('[emit] HM pego (hero='+heroCards(hm)+', dealt='+dealtCount(hm)+')'); } }catch(e){} }
        if(lastHM) snapshot(lastHM);
      }catch(e){} } });
      console.log('[emit] hook board (RoundStartBRC) armado.'); } }
  }catch(e){ console.log('[emit] (sem OnRoundStartBRC):', e); }
  // cacheia o HoldemManager: uma vez pego, re-emite a cada 2s (robusto a baixa atividade)
  // Re-emite a cada 2s: a mesa ATIVA (lastHM, board completo) + TODAS as outras mesas rastreadas,
  // cada uma lida do HM PROPRIO dela (VEZ/assentos frescos -> a 2a mesa nunca mais congela). Poda
  // ponteiros que deixaram de ser HoldemManager (mesa fechou) -> zero deref de lixo (mesma guarda da
  // snapshot). Provenencia dos ponteiros = msgs vivas, igual ao lastHM re-lido hoje (mesmo risco).
  setInterval(()=>{ try{
    if(!lastHM){ const hm=findHMStatic(); if(hm){ lastHM=hm; trackHM(hm); console.log('[emit] HM via SINGLETON (polling 2s)'); } }
    if(lastHM){ trackHM(lastHM); snapshot(lastHM); }
    let _actG=''; try{ if(lastHM&&!lastHM.isNull()) _actG=u16(getp(lastHM,'_gameid'))||''; }catch(e){}
    for(const g in _hmByRef){ if(g===_actG) continue; const hm=_hmByRef[g];
      if(!hm||hm.isNull()||!isHM(hm)){ delete _hmByRef[g]; continue; }   // mesa fechou -> poda (nunca re-le lixo)
      snapshot(hm); }
  }catch(e){} }, 2000);
  console.log('[emit] emissor de assentos armado (READ-ONLY, cache+2s).');
}
function go(){ try{ main(); }catch(e){ console.log('[emit] erro:', e.stack||e); } }
if(Process.findModuleByName(MOD)){ go(); } else { const id=setInterval(()=>{ if(Process.findModuleByName(MOD)){ clearInterval(id); go(); } },500); }
