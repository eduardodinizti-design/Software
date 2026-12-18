// F29 — harness offline do filtro de TIPO (chips) da Grade do Dia do cockpit.
//
// NAO reimplementa a logica: EXTRAI o bloco JS real (gradeFilter / gradeTypes /
// renderTypeFilter) de painel_cockpit.html e o executa num sandbox minimo com
// stubs de $ (DOM) / GRADE / TYPE_SEL, exatamente os nomes que as funcoes fecham.
// Assim o teste prova o codigo EMBARCADO, nao uma copia.
//
// Uso:  node f29_type_filter_harness.js [caminho/para/painel_cockpit.html]
// Saida: JSON {ok, passed, total, failures:[...]} em stdout; exit!=0 se algo falhar.
//
// Mantido sem 'use strict' de proposito: as declaracoes de funcao do eval precisam
// vazar para o escopo da IIFE (modo nao-estrito) para serem retornadas.

const fs = require("fs");
const path = require("path");

const htmlPath = process.argv[2] || path.join(__dirname, "painel_cockpit.html");

function fail(code, msg) {
  console.log(JSON.stringify({ ok: false, error: msg }));
  process.exit(code);
}

let html;
try {
  html = fs.readFileSync(htmlPath, "utf8");
} catch (e) {
  fail(2, "nao abriu " + htmlPath + ": " + e.message);
}

// --- extrai o bloco das 3 funcoes F29 ---------------------------------------
const START = "function gradeFilter(t){";
const END = "// --- F27:"; // comentario que segue renderTypeFilter no arquivo
const si = html.indexOf(START);
const ei = si >= 0 ? html.indexOf(END, si) : -1;
if (si < 0 || ei < 0) fail(2, "nao localizou o bloco F29 (marcadores gradeFilter/F27)");
const src = html.slice(si, ei);

for (const needle of ["function gradeFilter", "function gradeTypes", "function renderTypeFilter", "TYPE_SEL"]) {
  if (!src.includes(needle)) fail(2, "bloco F29 nao contem " + needle);
}

// --- sandbox: so os nomes que as funcoes fecham -----------------------------
const api = (function () {
  let GRADE = null;
  let TYPE_SEL = new Set();
  const ctrls = {
    "f-band": { value: "" },
    "f-game": { value: "" },
    "f-serie": { checked: false },
    "f-auto": { checked: false },
    "f-type": { innerHTML: "" },
  };
  const $ = (s) => ctrls[String(s).replace("#", "")] || null;
  // eslint-disable-next-line no-eval
  eval(src); // define gradeFilter / gradeTypes / renderTypeFilter neste escopo
  return {
    gradeFilter,
    gradeTypes,
    renderTypeFilter,
    ctrls,
    setGrade: (g) => { GRADE = g; },
    setSel: (arr) => { TYPE_SEL = new Set(arr); },
    getSel: () => [...TYPE_SEL],
  };
})();

// --- assercoes --------------------------------------------------------------
const failures = [];
let total = 0;
function check(name, cond) {
  total += 1;
  if (!cond) failures.push(name);
}
function eqJSON(a, b) { return JSON.stringify(a) === JSON.stringify(b); }

const GRADE = {
  tournaments: [
    { name: "A", type: "PKO", band: "LOW" },
    { name: "B", type: "Regular", band: "MICRO" },
    { name: "C", type: "Mystery", band: "ACIMA" },
    { name: "D", type: "PKO", band: "MICRO" },
    { name: "E", band: "LOW" }, // sem type -> bucket "—"
  ],
};
api.setGrade(GRADE);
const pass = (sel) => GRADE.tournaments.filter((t) => { api.setSel(sel); return api.gradeFilter(t); })
  .map((t) => t.name);

// 1) opcoes DERIVADAS da grade: unicas, ordenadas, typeless vira "—"
check("gradeTypes deriva unico+ordenado+bucket", eqJSON(api.gradeTypes(), ["Mystery", "PKO", "Regular", "—"]));

// 2) selecao vazia => NAO quebra a grade (tudo passa)
check("selecao vazia passa tudo", eqJSON(pass([]), ["A", "B", "C", "D", "E"]));

// 3) um tipo => so aquele tipo
check("PKO so PKO", eqJSON(pass(["PKO"]), ["A", "D"]));

// 4) multisselecao => uniao
check("PKO+Mystery uniao", eqJSON(pass(["PKO", "Mystery"]), ["A", "C", "D"]));

// 5) bucket "—" filtra os sem type
check("bucket — pega typeless", eqJSON(pass(["—"]), ["E"]));

// 6) tipo inexistente na grade => nada passa (vazio real, nao crash)
check("tipo ausente => vazio", eqJSON(pass(["Hyper"]), []));

// 7) coexistencia com o filtro de FAIXA (band): PKO & MICRO => so D
api.ctrls["f-band"].value = "MICRO";
api.setSel(["PKO"]);
check("coexiste com faixa band", eqJSON(GRADE.tournaments.filter(api.gradeFilter).map((t) => t.name), ["D"]));
api.ctrls["f-band"].value = "";

// 8) renderTypeFilter: limpa selecao morta (tipo saiu da grade)
api.setSel(["PKO", "FANTASMA"]);
api.renderTypeFilter();
check("render limpa selecao morta", eqJSON(api.getSel().sort(), ["PKO"]));

// 9) renderTypeFilter: pinta chip pressionado do tipo selecionado
check("render marca chip on", /data-type="PKO"[^>]*aria-pressed="true"/.test(api.ctrls["f-type"].innerHTML));

// 10) renderTypeFilter com grade vazia => innerHTML vazio (nao crash)
api.setGrade({ tournaments: [] });
api.setSel([]);
api.renderTypeFilter();
check("render grade vazia => vazio", api.ctrls["f-type"].innerHTML === "");

const ok = failures.length === 0;
console.log(JSON.stringify({ ok, passed: total - failures.length, total, failures }));
process.exit(ok ? 0 : 1);
