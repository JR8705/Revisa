from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from api.enums import (
    FontePrecoEnum,
    GrupoItemEnum,
    StatusManutencaoEnum,
    StatusOrcamentoEnum,
    TipoCombustivelEnum,
    TipoItemEnum,
    TipoManutencaoEnum,
)


class Base(DeclarativeBase):
    pass


class Veiculo(Base):
    __tablename__ = "veiculos"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_usuario: Mapped[int] = mapped_column(ForeignKey("usuarios.id"))
    marca: Mapped[str] = mapped_column(String(50))
    modelo: Mapped[str] = mapped_column(String(80))
    motor: Mapped[str | None] = mapped_column(String(30))
    combustivel: Mapped[TipoCombustivelEnum] = mapped_column(
        Enum(TipoCombustivelEnum, name="tipo_combustivel")
    )
    cilindrada: Mapped[Decimal | None] = mapped_column(Numeric(precision=3, scale=1))
    turbo: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false", nullable=False
    )
    placa: Mapped[str | None] = mapped_column(String(10))
    ano_fabricacao: Mapped[int] = mapped_column(SmallInteger)
    ano_modelo: Mapped[int] = mapped_column(SmallInteger)
    km_atual: Mapped[int] = mapped_column(Integer)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(150), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(255))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Sessao(Base):
    __tablename__ = "sessoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id", ondelete="CASCADE")
    )
    criada_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expira_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expira_maximo_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revogada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TokenRenovacao(Base):
    __tablename__ = "tokens_renovacao"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_sessao: Mapped[int] = mapped_column(ForeignKey("sessoes.id", ondelete="CASCADE"))
    hash: Mapped[str] = mapped_column(String(64), unique=True)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    usado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Oficina(Base):
    __tablename__ = "oficinas"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_usuario: Mapped[int | None] = mapped_column(ForeignKey("usuarios.id"))
    nome: Mapped[str] = mapped_column(String(120))
    cidade: Mapped[str | None] = mapped_column(String(80))
    telefone: Mapped[str | None] = mapped_column(String(20))
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CategoriaItem(Base):
    __tablename__ = "categorias_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(100), unique=True)
    grupo: Mapped[GrupoItemEnum] = mapped_column(Enum(GrupoItemEnum, name="grupo_item"))
    intervalo_km: Mapped[int | None] = mapped_column(Integer)
    intervalo_meses: Mapped[int | None] = mapped_column(Integer)


class Orcamento(Base):
    __tablename__ = "orcamentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_veiculo: Mapped[int] = mapped_column(ForeignKey("veiculos.id"))
    id_oficina: Mapped[int] = mapped_column(ForeignKey("oficinas.id"))
    data_emissao: Mapped[date] = mapped_column(Date)
    km: Mapped[int]
    status: Mapped[StatusOrcamentoEnum] = mapped_column(
        Enum(StatusOrcamentoEnum, name="status_orcamento"),
        default=StatusOrcamentoEnum.PENDENTE,
        server_default="PENDENTE",
    )
    arquivo_url: Mapped[str | None] = mapped_column(String(255))
    texto_extraido: Mapped[str | None] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ItemOrcamento(Base):
    __tablename__ = "itens_orcamento"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_orcamento: Mapped[int] = mapped_column(ForeignKey("orcamentos.id"))
    id_categoria: Mapped[int] = mapped_column(ForeignKey("categorias_item.id"))
    descricao: Mapped[str] = mapped_column(String(255))
    tipo: Mapped[TipoItemEnum] = mapped_column(Enum(TipoItemEnum, name="tipo_item"))
    quantidade: Mapped[Decimal] = mapped_column(
        Numeric(precision=10, scale=2), server_default="1"
    )
    valor_unitario: Mapped[Decimal] = mapped_column(Numeric(precision=10, scale=2))


class Manutencao(Base):
    __tablename__ = "manutencoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_veiculo: Mapped[int] = mapped_column(ForeignKey("veiculos.id"))
    id_orcamento: Mapped[int | None] = mapped_column(
        ForeignKey("orcamentos.id"), unique=True
    )
    descricao: Mapped[str | None] = mapped_column(String(255))
    data: Mapped[date] = mapped_column(Date)
    km: Mapped[int] = mapped_column(Integer)
    tipo: Mapped[TipoManutencaoEnum] = mapped_column(
        Enum(TipoManutencaoEnum, name="tipo_manutencao")
    )
    status: Mapped[StatusManutencaoEnum] = mapped_column(
        Enum(StatusManutencaoEnum, name="status_manutencao"),
        default=StatusManutencaoEnum.CONCLUIDA,
        server_default="CONCLUIDA",
    )
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ManutencaoCategoria(Base):
    __tablename__ = "manutencoes_categorias"

    id_manutencao: Mapped[int] = mapped_column(
        ForeignKey("manutencoes.id", ondelete="CASCADE"), primary_key=True
    )
    id_categoria: Mapped[int] = mapped_column(
        ForeignKey("categorias_item.id"), primary_key=True
    )


class PrecoReferencia(Base):
    __tablename__ = "precos_referencia"

    id: Mapped[int] = mapped_column(primary_key=True)
    id_categoria: Mapped[int] = mapped_column(ForeignKey("categorias_item.id"))
    codigo_peca: Mapped[str | None] = mapped_column(String(50))
    descricao: Mapped[str] = mapped_column(String(255))
    valor_min: Mapped[Decimal] = mapped_column(Numeric(precision=10, scale=2))
    valor_max: Mapped[Decimal] = mapped_column(Numeric(precision=10, scale=2))
    fonte: Mapped[FontePrecoEnum] = mapped_column(
        Enum(FontePrecoEnum, name="fonte_preco"),
        default=FontePrecoEnum.MANUAL,
        server_default="MANUAL",
    )
    amostras: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
