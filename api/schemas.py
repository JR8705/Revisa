from datetime import date
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from api.enums import (
    GrupoItemEnum,
    SeveridadeAlertaEnum,
    StatusManutencaoEnum,
    StatusOrcamentoEnum,
    TipoAlertaEnum,
    TipoCombustivelEnum,
    TipoItemEnum,
    TipoManutencaoEnum,
)
from api.regras import ano_valido, combustivel_valido, emissao_valida, texto_sem_nulo


def sem_nulo(texto):
    if texto is not None and not texto_sem_nulo(texto):
        raise ValueError("Texto com caractere inválido.")
    return texto


Texto = Annotated[str, AfterValidator(sem_nulo)]


class VeiculoResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    marca: str
    modelo: str
    motor: str | None
    combustivel: TipoCombustivelEnum
    cilindrada: Decimal | None
    turbo: bool
    ano_fabricacao: int
    ano_modelo: int
    km_atual: int


class VeiculoCriar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marca: Texto = Field(min_length=2, max_length=50)
    modelo: Texto = Field(min_length=2, max_length=80)
    motor: Texto | None = Field(default=None, max_length=30)
    combustivel: TipoCombustivelEnum
    cilindrada: Decimal | None = Field(
        default=None, gt=0, max_digits=3, decimal_places=1, allow_inf_nan=False
    )
    turbo: bool = Field(default=False)
    placa: Texto | None = Field(default=None, max_length=10)
    ano_fabricacao: int = Field(ge=1886, le=2027)
    ano_modelo: int = Field(ge=1886, le=2027)
    km_atual: int = Field(default=0, ge=0, le=6000000)

    @model_validator(mode="after")
    def verificar_anos(self) -> Self:

        if not ano_valido(self.ano_fabricacao, self.ano_modelo):
            raise ValueError(
                "O ano do modelo deve ser igual ao de fabricação ou no máximo 1 ano maior"
            )
        return self

    @model_validator(mode="after")
    def verificar_cilindrada(self) -> Self:

        if not combustivel_valido(self.combustivel, self.cilindrada):
            raise ValueError("Veículo elétrico não tem cilindrada.")
        return self


class VeiculoAtualizar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    marca: Texto = Field(default=None, min_length=2, max_length=50)
    modelo: Texto = Field(default=None, min_length=2, max_length=80)
    motor: Texto | None = Field(default=None, max_length=30)
    combustivel: TipoCombustivelEnum = Field(default=None)
    cilindrada: Decimal | None = Field(
        default=None, gt=0, max_digits=3, decimal_places=1, allow_inf_nan=False
    )
    turbo: bool = Field(default=None)
    placa: Texto | None = Field(default=None, max_length=10)
    ano_fabricacao: int = Field(default=None, ge=1886, le=2027)
    ano_modelo: int = Field(default=None, ge=1886, le=2027)
    km_atual: int = Field(default=None, ge=0, le=6000000)


class OrcamentoResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    id_veiculo: int
    id_oficina: int
    data_emissao: date
    km: int
    status: StatusOrcamentoEnum


class OrcamentoCriar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_oficina: int = Field(gt=0, le=2147483647)
    data_emissao: date
    km: int = Field(ge=0, le=6000000)

    @field_validator("data_emissao")
    @classmethod
    def verificar_emissao(cls, data_emissao: date) -> date:

        if not emissao_valida(data_emissao):
            raise ValueError("A data de emissão não pode ser maior que a data atual.")
        return data_emissao


class ItemOrcamentoResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    id_categoria: int
    descricao: str
    tipo: TipoItemEnum
    quantidade: Decimal
    valor_unitario: Decimal
    subtotal: Decimal


class OrcamentoDetalheResposta(OrcamentoResposta):
    itens: list[ItemOrcamentoResposta]
    total: Decimal


class OrcamentoResumoResposta(OrcamentoResposta):
    total: Decimal


class OficinaCriar(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        json_schema_extra={
            "examples": [
                {
                    "nome": "Auto Center Primavera",
                    "cidade": "Campinas",
                    "telefone": "(19) 3201-1001",
                }
            ]
        },
    )

    nome: Texto = Field(min_length=2, max_length=120)
    cidade: Texto | None = Field(default=None, min_length=2, max_length=80)
    telefone: Texto | None = Field(
        default=None, min_length=8, max_length=20, pattern=r"^[0-9 ()+-]+$"
    )


class OficinaResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    cidade: str | None
    telefone: str | None


class ItemOrcamentoCriar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id_categoria: int = Field(gt=0, le=2147483647)
    descricao: Texto = Field(min_length=1, max_length=255)
    tipo: TipoItemEnum
    quantidade: Decimal = Field(
        gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False
    )
    valor_unitario: Decimal = Field(
        ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False
    )


class ItemOrcamentoAtualizar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id_categoria: int = Field(default=None, gt=0, le=2147483647)
    descricao: Texto = Field(default=None, min_length=1, max_length=255)
    tipo: TipoItemEnum = Field(default=None)
    quantidade: Decimal = Field(
        default=None, gt=0, max_digits=10, decimal_places=2, allow_inf_nan=False
    )
    valor_unitario: Decimal = Field(
        default=None, ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False
    )

    @model_validator(mode="after")
    def verificar_campos(self) -> Self:

        if not self.model_fields_set:
            raise ValueError("Envie pelo menos um campo.")
        return self


class OrcamentoAtualizar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_oficina: int = Field(default=None, gt=0, le=2147483647)
    data_emissao: date = Field(default=None)
    km: int = Field(default=None, ge=0, le=6000000)
    status: Literal[StatusOrcamentoEnum.APROVADO, StatusOrcamentoEnum.RECUSADO] = Field(
        default=None
    )

    @field_validator("data_emissao")
    @classmethod
    def verificar_emissao(cls, data_emissao: date) -> date:

        if not emissao_valida(data_emissao):
            raise ValueError("A data de emissão não pode ser maior que a data atual.")
        return data_emissao

    @model_validator(mode="after")
    def verificar_campos(self) -> Self:

        if not self.model_fields_set:
            raise ValueError("Envie pelo menos um campo.")
        return self


class ManutencaoCriar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data: date
    km: int = Field(ge=0, le=6000000)
    tipo: TipoManutencaoEnum

    @field_validator("data")
    @classmethod
    def verificar_data(cls, data: date) -> date:

        if not emissao_valida(data):
            raise ValueError(
                "A data da manutenção não pode ser maior que a data atual."
            )
        return data


class ManutencaoAvulsaCriar(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    data: date
    km: int = Field(ge=0, le=6000000)
    tipo: TipoManutencaoEnum
    descricao: Texto = Field(min_length=1, max_length=255)
    categorias: list[Annotated[int, Field(gt=0, le=2147483647)]] = Field(
        min_length=1, max_length=20
    )

    @field_validator("data")
    @classmethod
    def verificar_data(cls, data: date) -> date:

        if not emissao_valida(data):
            raise ValueError(
                "A data da manutenção não pode ser maior que a data atual."
            )
        return data

    @field_validator("categorias")
    @classmethod
    def verificar_categorias(cls, categorias: list[int]) -> list[int]:

        if len(set(categorias)) != len(categorias):
            raise ValueError("Categoria repetida.")
        return categorias


class ManutencaoResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    id_veiculo: int
    id_orcamento: int | None
    data: date
    km: int
    tipo: TipoManutencaoEnum
    status: StatusManutencaoEnum
    descricao: str | None
    categorias: list[int] = []


class UsuarioResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    email: str


class UsuarioCriar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nome: Texto = Field(min_length=2, max_length=100)
    email: EmailStr = Field(min_length=6, max_length=150)
    senha: str = Field(min_length=8, max_length=128)


class LoginEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: EmailStr = Field(max_length=150)
    senha: str = Field(max_length=128)


class ContaApagar(BaseModel):
    model_config = ConfigDict(extra="forbid")

    senha: str = Field(max_length=128)


class RenovacaoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: Texto = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


class TokenResposta(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = Field(default="bearer")
    expires_in: int


class AlertaResposta(BaseModel):
    tipo: TipoAlertaEnum
    severidade: SeveridadeAlertaEnum
    id_item: int | None
    mensagem: str


class ReferenciaComunidade(BaseModel):
    mediana: Decimal
    usuarios: int
    diferenca_percentual: Decimal


class ReferenciaMercado(BaseModel):
    valor_min: Decimal
    valor_max: Decimal


class ComparacaoItemResposta(ItemOrcamentoResposta):
    comunidade: ReferenciaComunidade | None
    mercado: ReferenciaMercado | None


class ErroResposta(BaseModel):
    detail: str


class StatusResposta(BaseModel):
    nome: str
    versao: str


class CategoriaResposta(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    grupo: GrupoItemEnum
    intervalo_km: int | None
    intervalo_meses: int | None
