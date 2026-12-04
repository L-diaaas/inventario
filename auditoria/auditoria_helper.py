from flask import g, request
from auditoria.auditoria_model import AuditoriaLog
from config import db

def registrar_auditoria(acao, entidade, entidade_id=None, descricao=None, commit=True):
    """
    Registra uma ação no log de auditoria.
    - acao: 'criou' | 'atualizou' | 'deletou' | 'login'
    - entidade: 'maquina', 'nobreak', 'memoria_ram', ...
    """
    membro_id = None
    if hasattr(g, 'membro') and g.membro:
        membro_id = g.membro.id

    log = AuditoriaLog(
        membro_id=membro_id,
        acao=acao,
        entidade=entidade,
        entidade_id=entidade_id,
        descricao=descricao,
    )
    db.session.add(log)
    if commit:
        try:
            db.session.commit()
        except Exception:
            db.session.rollback()
    return log