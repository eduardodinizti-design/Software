"""REGRA de limpeza de órfãos (bug 29/11): num launch MULTI-CONTA (iniciar_suprema_duo) os agentes
c0/c1 são IRMÃOS (mesmo pai = o launcher). O _kill_other_agents() do c0 matava o c1 ('matei cópias
órfãs') ANTES de o c1 imprimir o banner -> a 2ª conta nunca clicava (log c1 = 0 bytes). O predicado
puro _should_kill_agent agora protege irmãos (mesmo pai OU mesmo cohort NVT_PARENT_PID) e mata só
órfãos de sessão anterior (pai diferente/morto)."""
from suprema_agente import _should_kill_agent

LAUNCHER = 20916          # pid do iniciar_suprema_duo (pai dos 2 agentes)
ME = 12756                # c0 (eu)
SIBLING = 6384            # c1 (irmão do mesmo duo)
AGENT_CMD = ['python.exe', '-I', '-u', 'suprema_agente.py', '--pid', '8932', '--hwnd', '132926']


def _call(pid, ppid, cohort=None, name='python.exe', cmdline=None, my_cohort=str(LAUNCHER)):
    return _should_kill_agent(pid=pid, name=name, cmdline=cmdline if cmdline is not None else AGENT_CMD,
                              ppid=ppid, cohort=cohort, me=ME, pp=LAUNCHER, my_cohort=my_cohort)


def test_irmao_do_duo_mesmo_pai_nao_morre():
    # c0 vê c1: mesmo pai (LAUNCHER) -> IRMÃO -> NÃO mata (este era o bug)
    assert _call(SIBLING, ppid=LAUNCHER) is False


def test_irmao_por_cohort_nao_morre():
    # mesmo cohort NVT_PARENT_PID mesmo que o ppid não bata (ex.: shell intermediário)
    assert _call(SIBLING, ppid=999, cohort=str(LAUNCHER)) is False


def test_orfao_sessao_anterior_morre():
    # pai diferente e cohort diferente -> órfão de sessão antiga -> MATA (intenção original preservada)
    assert _call(7777, ppid=4444, cohort='4444') is True


def test_orfao_sem_cohort_morre():
    # órfão antigo sem NVT_PARENT_PID no env -> ainda morre
    assert _call(7777, ppid=4444, cohort=None) is True


def test_nunca_mata_a_si_nem_o_pai():
    assert _call(ME, ppid=LAUNCHER) is False
    assert _call(LAUNCHER, ppid=1) is False


def test_nao_mata_processo_que_nao_e_agente():
    assert _call(5555, ppid=1, name='python.exe', cmdline=['python.exe', 'outra_coisa.py']) is False
    assert _call(5555, ppid=1, name='chrome.exe', cmdline=AGENT_CMD) is False


def test_sem_cohort_proprio_usa_so_o_pai():
    # my_cohort None (launch avulso): irmão por pai ainda protegido; órfão com pai != ainda morre
    assert _call(SIBLING, ppid=LAUNCHER, my_cohort=None) is False
    assert _call(7777, ppid=4444, my_cohort=None) is True
