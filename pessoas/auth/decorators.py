from functools import wraps
from flask import jsonify, g
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity

from config import db
from pessoas.equipe_ti.equipe_ti_model import EquipeTI


ROLE_SUPER_ADMIN = 'super_admin'
ROLE_TI = 'ti'
ROLE_ESTAGIARIO = 'estagiario'

ROLES_TI = {ROLE_SUPER_ADMIN, ROLE_TI} 


def requer_role(*roles):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            verify_jwt_in_request()

            try:
                membro_id = int(get_jwt_identity())
            except (TypeError, ValueError):
                return jsonify({'error': 'Token inválido.'}), 401

            membro = db.session.get(EquipeTI, membro_id)

            if not membro or not membro.ativo:
                return jsonify({'error': 'Conta inexistente ou inativa.'}), 401

            roles_permitidas = set(roles) | ROLES_TI
            if membro.role not in roles_permitidas:
                return jsonify({
                    'error': f'Acesso negado. Role {membro.role!r} não autorizado.'
                }), 403

            g.membro = membro

            return f(*args, **kwargs)
        return wrapper
    return decorator

apenas_ti = requer_role()  