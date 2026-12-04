from config import db

STATUS_MEMORIA_RAM = ('livre', 'em_uso', 'sucata', 'sobrando')

class MemoriaRam(db.Model):
    __tablename__ = 'memoria_ram'

    id = db.Column(db.Integer, primary_key=True)
    quantidade = db.Column(db.Integer, nullable=False)
    status = db.Column(
        db.Enum(*STATUS_MEMORIA_RAM, name='status_memoria_ram'),
        nullable=False,
        default='livre'
    )

    tipo_memoria_ram_id = db.Column(db.Integer, db.ForeignKey('tipo_memoria_ram.id'), nullable=False)
    maquina_id = db.Column(db.Integer, db.ForeignKey('maquinas.id'), nullable=True)

    maquina = db.relationship('Maquina', backref='memorias_ram')

    def __init__(self, quantidade, tipo_memoria_ram_id, status='livre', maquina_id=None):
        self.quantidade = quantidade
        self.tipo_memoria_ram_id = tipo_memoria_ram_id
        self.status = status
        self.maquina_id = maquina_id

    def to_dict(self):
        return {
            'id': self.id,
            'quantidade': self.quantidade,
            'status': self.status,
            'maquina_id': self.maquina_id,
            'maquina': {
                'id': self.maquina.id,
                'nome': self.maquina.nome,
                's_tag': self.maquina.s_tag
            } if self.maquina else None,
            'tipo_memoria_ram': {
                'id': self.tipo_memoria_ram.id,
                'tipo': self.tipo_memoria_ram.tipo
            } if self.tipo_memoria_ram else None
        }

def validar_quantidade(quantidade):
    if isinstance(quantidade, bool) or not isinstance(quantidade, int):
        return None, ({'error': 'A quantidade de memória RAM é obrigatória e deve ser um número inteiro (em GB).'}, 400)
    if quantidade < 1:
        return None, ({'error': 'A quantidade deve ser no mínimo 1 GB.'}, 400)
    if quantidade > 1024:
        return None, ({'error': 'A quantidade deve ser no máximo 1024 GB.'}, 400)

    return quantidade, None