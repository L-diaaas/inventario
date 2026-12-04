"""Helpers centralizados de transição de status de componentes.

Regras:
- Componente novo: 'livre'
- Alocado: 'em_uso' (a partir de livre/sobrando)
- Desalocado: 'livre' (exceto se for 'sucata')
- Sucata manual: desaloca + 'sucata'
- Componente 'sucata' nunca realoca
- Máquina vira sucata:
    * internos (RAM/Proc/Arm/Headset): continuam alocados, status -> 'livre'
    * periféricos (Monitor/Mouse/Teclado): desalocam, status -> 'livre'
- Máquina volta de sucata para em_uso:
    * internos que ficaram 'livre' por causa da sucata -> 'em_uso'
    * periféricos NÃO voltam (TI realoca manualmente)
- Máquina deletada: desaloca todos -> 'livre'
"""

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
def _perifericos(maquina):
    itens = []
    for rel in ('monitor', 'monitor_secundario', 'teclado', 'mouse'):
        item = getattr(maquina, rel, None)
        if item:
            itens.append(item)
    return itens


# ── Transições unitárias ─────────────────────────────────────────
def alocar(componente, maquina_id):
    """Aloca um componente livre/sobrando à máquina."""
    if componente.status == 'sucata':
        return  # nunca realoca sucata
    componente.maquina_id = maquina_id
    if componente.status in ('livre', 'sobrando'):
        componente.status = 'em_uso'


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


# ── Transições em massa (por máquina) ────────────────────────────
def propagar_maquina_em_sucata(maquina):
    """Chamado quando a máquina vira sucata."""
    # Internos continuam alocados, mas viram 'livre'
    for comp in _internos(maquina):
        if comp.status != 'sucata':
            comp.status = 'livre'

    # Periféricos desalocam e viram 'livre'
    for per in _perifericos(maquina):
        if per.status != 'sucata':
            per.status = 'livre'
        # Solta a FK na máquina
        for rel in ('monitor', 'monitor_secundario', 'teclado', 'mouse'):
            if getattr(maquina, rel, None) is per:
                setattr(maquina, rel + '_id', None)


def propagar_maquina_em_uso(maquina):
    """Chamado quando a máquina volta de sucata para em_uso."""
    # Só internos que ficaram 'livre' voltam para 'em_uso'
    for comp in _internos(maquina):
        if comp.status == 'livre':
            comp.status = 'em_uso'
    # Periféricos NÃO voltam — precisam ser realocados manualmente


def desalocar_tudo_da_maquina(maquina):
    """Chamado antes de deletar a máquina."""
    for comp in _internos(maquina):
        desalocar(comp)
    for per in _perifericos(maquina):
        desalocar(per)


# ── Sincronização de listas (RAM/Arm/Proc) ───────────────────────
def sincronizar_componentes(maquina, modelo, ids_alvo):
    """Sincroniza uma categoria de componentes alocados à máquina.

    ids_alvo: lista de IDs desejados (ou None para não mexer).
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
        alocar(comp, maquina.id)