from config import db

class Mesa(db.Model):
    __tablename__ = 'mesas'

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    status = db.Column(
        db.Enum('livre', 'ocupada', 'sucata', 'inativa', 'refeitorio', name='status_mesa'),
        nullable=False,
        default='livre',
    )

    andar_id = db.Column(db.Integer, db.ForeignKey('andares.id'), nullable=False)
    maquina_id = db.Column(db.Integer, db.ForeignKey('maquinas.id'), nullable=True)

    maquina = db.relationship('Maquina', back_populates='mesa')

    def __init__(self, nome, andar_id, status='livre', maquina_id=None):
        self.nome = nome
        self.andar_id = andar_id
        self.status = status
        self.maquina_id = maquina_id

    def to_dict(self):
        colaborador_dict = None
        maquina_dict = None

        if self.maquina:
            maquina_dict = {
                'id': self.maquina.id,
                'nome': self.maquina.nome,
                's_tag': self.maquina.s_tag,
            }
            if self.maquina.colaborador:
                colaborador_dict = {
                    'id': self.maquina.colaborador.id,
                    'nome': self.maquina.colaborador.nome_completo,
                    'nome_completo': self.maquina.colaborador.nome_completo,
                    'cargo': self.maquina.colaborador.cargo,
                }

        return {
            'id': self.id,
            'nome': self.nome,
            'numero': self.nome,
            'status': self.status,
            'andar_id': self.andar_id,
            'andar': {
                'id': self.andar.id,
                'nome': self.andar.nome,
            } if self.andar else None,
            'maquina_id': self.maquina_id,
            'maquina': maquina_dict,
            'colaborador': colaborador_dict,
        }

def validar_nome(nome, andar_id, id_atual=None):
    if not isinstance(nome, str) or not nome.strip():
        return None, ({'error': 'A identificação da mesa é obrigatória.'}, 400)

    nome = nome.strip()
    if len(nome) < 2 or len(nome) > 100:
        return None, ({'error': 'A identificação da mesa deve ter entre 2 e 100 caracteres.'}, 400)

    if isinstance(andar_id, bool) or not isinstance(andar_id, int):
        return None, ({'error': 'O andar é obrigatório.'}, 400)

    query = Mesa.query.filter(
        db.func.lower(Mesa.nome) == nome.lower(),
        Mesa.andar_id == andar_id,
    )
    if id_atual:
        query = query.filter(Mesa.id != id_atual)
    if query.first():
        return None, ({'error': 'Já existe uma mesa com esse nome neste andar.'}, 409)

    return nome, None