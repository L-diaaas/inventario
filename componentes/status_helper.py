from config import db


# ── Internos (FK fica no componente: maquina_id) ─────────────────
def _internos(maquina):
    from componentes.memoria_ram.memoria_ram_model import MemoriaRam
    from componentes.armazenamento.armazenamento_model import Armazenamento
    from componentes.processador.processador_model import Processador
    from perifericos.headset.headset_model import Headset

    return (
        MemoriaRam.query.filter_by(maquina_id=maquina.id).all()
        + Armazenamento.query.filter_by(maquina_id=maquina.id).all()
        + Processador.query.filter_by(maquina_id=maquina.id).all()
        + Headset.query.filter_by(maquina_id=maquina.id).all()
    )


# ── Periféricos (FK fica em Maquina) ─────────────────────────────
PERIFERICOS_REL = ('monitor', 'monitor_secundario', 'teclado', 'mouse')


def _perifericos(maquina):
    itens = []
    for rel in PERIFERICOS_REL:
        item = getattr(maquina, rel, None)
        if item:
            itens.append(item)
    return itens


def _soltar_periferico_da_maquina(maquina, periferico):
    for rel in PERIFERICOS_REL:
        if getattr(maquina, rel, None) is periferico:
            setattr(maquina, rel + '_id', None)


# ── Transições unitárias ─────────────────────────────────────────
def alocar(componente, maquina_id, maquina_status='em_uso'):
    """Aloca componente a uma máquina. Status deriva do status da máquina."""
    if componente.status == 'sucata':
        return
    componente.maquina_id = maquina_id
    componente.status = 'em_uso' if maquina_status == 'em_uso' else 'livre'


def desalocar(componente):
    """Desaloca componente; sucata permanece sucata."""
    if componente.status == 'sucata':
        return
    componente.maquina_id = None
    componente.status = 'livre'


def marcar_sucata_manual(componente):
    """Sucata manual: desaloca e trava como sucata."""
    componente.maquina_id = None
    componente.status = 'sucata'


def marcar_sucata_periferico(maquina, periferico):
    """Sucata manual de periférico: solta a FK na máquina e trava como sucata."""
    if periferico.status == 'sucata':
        return
    _soltar_periferico_da_maquina(maquina, periferico)
    periferico.status = 'sucata'


# ── Transições em massa (por máquina) ────────────────────────────

def propagar_maquina_em_uso(maquina):
    """Máquina entrou em em_uso: tudo alocado (não-sucata) vira em_uso."""
    for comp in _internos(maquina):
        if comp.status != 'sucata':
            comp.status = 'em_uso'
    for per in _perifericos(maquina):
        if per.status != 'sucata':
            per.status = 'em_uso'


def propagar_maquina_nao_em_uso(maquina):
    """Máquina saiu de em_uso (sobrando/sucata/inativo): tudo alocado
    fica livre, mas a FK é preservada."""
    for comp in _internos(maquina):
        if comp.status != 'sucata':
            comp.status = 'livre'
    for per in _perifericos(maquina):
        if per.status != 'sucata':
            per.status = 'livre'


def desalocar_tudo_da_maquina(maquina):
    """Chamado antes de deletar a máquina: solta tudo."""
    for comp in _internos(maquina):
        desalocar(comp)
    for per in _perifericos(maquina):
        desalocar(per)
        _soltar_periferico_da_maquina(maquina, per)


# ── Sincronização de listas (RAM/Arm/Proc) ───────────────────────
def sincronizar_componentes(maquina, modelo, ids_alvo):
    """Sincroniza uma categoria de componentes alocados à máquina.

    ids_alvo: lista de IDs desejados (ou None para não mexer).
    Status resultante depende do status da máquina.
    """
    if ids_alvo is None:
        return

    atuais = {c.id: c for c in modelo.query.filter_by(maquina_id=maquina.id).all()}

    # Remove os que saíram
    for cid, comp in atuais.items():
        if cid not in ids_alvo:
            desalocar(comp)

    # Aloca os novos
    for comp in modelo.query.filter(modelo.id.in_(ids_alvo)).all():
        alocar(comp, maquina.id, maquina_status=maquina.status)