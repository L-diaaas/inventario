from datetime import date, datetime
from config import db

STATUS_MAQUINA = ('em_uso', 'sucata', 'sobrando')

class Maquina(db.Model):
    __tablename__ = 'maquinas'

    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False, unique=True)
    s_tag = db.Column(db.String(50), nullable=False, unique=True)
    status = db.Column(
        db.Enum(*STATUS_MAQUINA, name='status_maquina'),
        nullable=False,
        default='em_uso'
    )
    internet = db.Column(db.Boolean, nullable=False, default=True)
    data_compra = db.Column(db.Date, nullable=True)
    fim_garantia = db.Column(db.Date, nullable=True)
    data_manutencao = db.Column(db.Date, nullable=True)
    observacoes = db.Column(db.Text, nullable=True)

    modelo_id = db.Column(db.Integer, db.ForeignKey('modelos_maquinas.id'), nullable=False)

    colaborador_id = db.Column(db.Integer, db.ForeignKey('colaboradores.id'), nullable=True)
    nobreak_id = db.Column(db.Integer, db.ForeignKey('nobreaks.id'), nullable=True)
    sistema_operacional_id = db.Column(db.Integer, db.ForeignKey('sistemas_operacionais.id'), nullable=True)
    monitor_id = db.Column(db.Integer, db.ForeignKey('monitores.id'), nullable=True)
    monitor_secundario_id = db.Column(db.Integer, db.ForeignKey('monitores.id'), nullable=True)
    teclado_id = db.Column(db.Integer, db.ForeignKey('teclados.id'), nullable=True)
    mouse_id = db.Column(db.Integer, db.ForeignKey('mouses.id'), nullable=True)

    # Relações
    modelo = db.relationship('ModeloMaquina')
    colaborador = db.relationship('Colaboradores')
    nobreak = db.relationship('Nobreak')
    sistema_operacional = db.relationship('SistemaOperacional')
    monitor = db.relationship('Monitor', foreign_keys=[monitor_id])
    monitor_secundario = db.relationship('Monitor', foreign_keys=[monitor_secundario_id])
    teclado = db.relationship('Teclado')
    mouse = db.relationship('Mouse')

    # Relação inversa com Mesa (a FK fica em Mesa.maquina_id)
    mesa = db.relationship('Mesa', back_populates='maquina', uselist=False)

    def __init__(self, nome, s_tag, modelo_id, status='em_uso', internet=True,
                 data_compra=None, fim_garantia=None, data_manutencao=None,
                 observacoes=None,
                 colaborador_id=None, nobreak_id=None, sistema_operacional_id=None,
                 monitor_id=None, monitor_secundario_id=None, teclado_id=None, mouse_id=None):
        self.nome = nome
        self.s_tag = s_tag
        self.modelo_id = modelo_id
        self.status = status
        self.internet = internet
        self.data_compra = data_compra
        self.fim_garantia = fim_garantia
        self.data_manutencao = data_manutencao
        self.observacoes = observacoes
        self.colaborador_id = colaborador_id
        self.nobreak_id = nobreak_id
        self.sistema_operacional_id = sistema_operacional_id
        self.monitor_id = monitor_id
        self.monitor_secundario_id = monitor_secundario_id
        self.teclado_id = teclado_id
        self.mouse_id = mouse_id

    def to_dict(self):
        from componentes.memoria_ram.memoria_ram_model import MemoriaRam
        from componentes.processador.processador_model import Processador
        from componentes.armazenamento.armazenamento_model import Armazenamento
        from perifericos.headset.headset_model import Headset

        slots_ram_total = self.modelo.slots_ram_total if (self.modelo and self.modelo.slots_ram_total) else 2

        rams = MemoriaRam.query.filter_by(maquina_id=self.id).all()
        slots_ram_usados = len(rams)
        memoria_ram_total = sum(ram.quantidade for ram in rams)

        procs = Processador.query.filter_by(maquina_id=self.id).all()
        arms = Armazenamento.query.filter_by(maquina_id=self.id).all()
        headsets = Headset.query.filter_by(maquina_id=self.id).all()

        # Localização derivada da Mesa
        localizacao = None
        mesa_dict = None
        if self.mesa:
            andar_nome = self.mesa.andar.nome if self.mesa.andar else None
            mesa_dict = {
                'id': self.mesa.id,
                'nome': self.mesa.nome,
                'status': self.mesa.status,
                'andar': {
                    'id': self.mesa.andar.id,
                    'nome': andar_nome,
                } if self.mesa.andar else None,
            }
            if andar_nome:
                localizacao = f'{andar_nome} - {self.mesa.nome}'
            else:
                localizacao = self.mesa.nome

        return {
            'id': self.id,
            'nome': self.nome,
            's_tag': self.s_tag,
            'status': self.status,
            'internet': self.internet,
            'observacoes': self.observacoes,
            'data_compra': _iso(self.data_compra),
            'fim_garantia': _iso(self.fim_garantia),
            'em_garantia': bool(self.fim_garantia and self.fim_garantia >= date.today()),
            'data_manutencao': _iso(self.data_manutencao),
            'modelo': _modelo_dict(self.modelo),
            'slots_ram_total': slots_ram_total,
            'slots_ram_usados': slots_ram_usados,
            'memoria_ram_total': memoria_ram_total,
            'colaborador': {
                'id': self.colaborador.id,
                'nome': self.colaborador.nome_completo,
                'nome_completo': self.colaborador.nome_completo,
                'cargo': self.colaborador.cargo,
            } if self.colaborador else None,
            'nobreak': {
                'id': self.nobreak.id,
                'nome': self.nobreak.codigo,
                'codigo': self.nobreak.codigo,
                'status': self.nobreak.status,
                'foto_url': f'/nobreaks/{self.nobreak.id}/foto' if self.nobreak.foto else None,
            } if self.nobreak else None,
            'sistema_operacional': {
                'id': self.sistema_operacional.id,
                'nome': self.sistema_operacional.versao,
                'versao': self.sistema_operacional.versao,
            } if self.sistema_operacional else None,
            'monitor': _monitor_dict(self.monitor),
            'monitor_secundario': _monitor_dict(self.monitor_secundario),
            'teclado': _teclado_mouse_dict(self.teclado),
            'mouse': _teclado_mouse_dict(self.mouse),
            'processadores': [p.to_dict() for p in procs],
            'armazenamentos': [a.to_dict() for a in arms],
            'memorias_ram': [r.to_dict() for r in rams],
            'headsets': [h.to_dict() for h in headsets],
            # Mesa / localização
            'mesa': mesa_dict,
            'localizacao': localizacao,
        }


def _iso(data):
    return data.isoformat() if data else None


def _modelo_dict(modelo):
    if not modelo:
        return None
    return {
        'id': modelo.id,
        'nome': modelo.nome,
        'slots_ram_total': modelo.slots_ram_total,
        'marca': {'id': modelo.marca.id, 'nome': modelo.marca.nome} if modelo.marca else None,
    }


def _monitor_dict(monitor):
    if not monitor:
        return None
    marca = monitor.marca.nome if monitor.marca else 'Sem marca'
    polegadas = f'{float(monitor.polegadas):g}'
    return {
        'id': monitor.id,
        'nome': f'{marca} {polegadas}"',
        'polegadas': float(monitor.polegadas),
        'marca': marca,
        'status': monitor.status,
    }


def _teclado_mouse_dict(item):
    if not item:
        return None
    marca = item.marca.nome if item.marca else 'Sem marca'
    return {
        'id': item.id,
        'nome': f'{marca} ({item.tipo})',
        'tipo': item.tipo,
        'marca': marca,
        'status': item.status,
    }


def _validar_texto_unico(valor, coluna, rotulo, minimo, maximo, id_atual):
    if not isinstance(valor, str) or not valor.strip():
        return None, ({'error': f'{rotulo} é obrigatório.'}, 400)

    valor = valor.strip()
    if len(valor) < minimo:
        return None, ({'error': f'{rotulo} deve ter no mínimo {minimo} caracteres.'}, 400)
    if len(valor) > maximo:
        return None, ({'error': f'{rotulo} deve ter no máximo {maximo} caracteres.'}, 400)

    query = Maquina.query.filter(db.func.lower(coluna) == valor.lower())
    if id_atual:
        query = query.filter(Maquina.id != id_atual)
    if query.first():
        return None, ({'error': f'Já existe uma máquina com esse valor em {rotulo.lower()}.'}, 409)

    return valor, None


def validar_nome_maquina(nome, id_atual=None):
    return _validar_texto_unico(nome, Maquina.nome, 'O nome da máquina', 2, 100, id_atual)


def validar_s_tag(s_tag, id_atual=None):
    return _validar_texto_unico(s_tag, Maquina.s_tag, 'A service tag', 2, 50, id_atual)


def validar_status(status):
    if status not in STATUS_MAQUINA:
        return None, ({'error': f'Status inválido. Use um destes: {", ".join(STATUS_MAQUINA)}.'}, 400)
    return status, None


def validar_internet(valor):
    if isinstance(valor, bool):
        return valor, None
    if isinstance(valor, int) and valor in (0, 1):
        return bool(valor), None
    if isinstance(valor, str):
        texto = valor.strip().lower()
        if texto in ('sim', 's', 'true', '1'):
            return True, None
        if texto in ('nao', 'não', 'n', 'false', '0'):
            return False, None
    return None, ({'error': 'O campo internet deve ser sim ou não (true/false).'}, 400)


def validar_data(valor, rotulo):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None, None
    if not isinstance(valor, str):
        return None, ({'error': f'{rotulo} deve ser uma string no formato AAAA-MM-DD.'}, 400)
    try:
        return datetime.strptime(valor.strip(), '%Y-%m-%d').date(), None
    except ValueError:
        return None, ({'error': f'{rotulo} inválida. Use o formato AAAA-MM-DD.'}, 400)


def validar_observacoes(valor):
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None, None
    if not isinstance(valor, str):
        return None, ({'error': 'Observações devem ser texto.'}, 400)
    if len(valor) > 2000:
        return None, ({'error': 'Observações devem ter no máximo 2000 caracteres.'}, 400)
    return valor.strip(), None


def validar_coerencia_datas(data_compra, fim_garantia, data_manutencao):
    hoje = date.today()
    if data_compra and data_compra > hoje:
        return ({'error': 'A data de compra não pode estar no futuro.'}, 400)
    if data_manutencao and data_manutencao > hoje:
        return ({'error': 'A data da manutenção não pode estar no futuro.'}, 400)
    if data_compra and fim_garantia and fim_garantia < data_compra:
        return ({'error': 'O fim da garantia não pode ser anterior à data de compra.'}, 400)
    if data_compra and data_manutencao and data_manutencao < data_compra:
        return ({'error': 'A data da manutenção não pode ser anterior à data de compra.'}, 400)
    return None