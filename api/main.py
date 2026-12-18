from datetime import UTC, date, datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import (
    String,
    delete,
    func,
    literal,
    select,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from api.alertas import gerar_alertas
from api.comparacao import gerar_comparacao, referencia_comunidade
from api.config import (
    CATEGORIAS_SEM_COMPARACAO,
    CORS_ORIGENS,
    DESLOCAMENTO_MAXIMO,
    DIAS_CONTA_COMUNIDADE,
    JANELA_CADASTRO,
    JANELA_EXCLUSAO,
    JANELA_LOGIN,
    JANELA_RENOVACAO,
    JWT_EXPIRA_EM_MINUTOS,
    LIMITE_CADASTRO_IP,
    LIMITE_EXCLUSAO_CONTA,
    LIMITE_LOGIN_EMAIL,
    LIMITE_LOGIN_IP,
    LIMITE_RENOVACAO_IP,
    MESES_COMUNIDADE,
    MINIMO_USUARIOS_COMUNIDADE,
    NOME_API,
    PAGINA_MAXIMA,
    PAGINA_PADRAO,
    SESSAO_DIAS_MAXIMO,
    SESSAO_DIAS_SEM_USO,
    SESSOES_POR_USUARIO,
    VERSAO_API,
)
from api.database import engine
from api.enums import FontePrecoEnum, StatusOrcamentoEnum
from api.erros import erro_422, erro_429, validacao_sem_input
from api.limite import ip_do_cliente, tentativas
from api.models import (
    CategoriaItem,
    ItemOrcamento,
    Manutencao,
    ManutencaoCategoria,
    Oficina,
    Orcamento,
    PrecoReferencia,
    Sessao,
    TokenRenovacao,
    Usuario,
    Veiculo,
)
from api.registros import avisar_erro_banco, avisar_reuso_sessao
from api.regras import (
    ano_valido,
    calcular_subtotal,
    calcular_total,
    combustivel_valido,
    data_manutencao_valida,
    inicio_janela,
    km_manutencao_valido,
    prazo_sem_uso,
    sessao_aberta,
    transicao_valida,
)
from api.schemas import (
    AlertaResposta,
    CategoriaResposta,
    ComparacaoItemResposta,
    ContaApagar,
    ErroResposta,
    ItemOrcamentoAtualizar,
    ItemOrcamentoCriar,
    ItemOrcamentoResposta,
    LoginEntrada,
    ManutencaoAvulsaCriar,
    ManutencaoCriar,
    ManutencaoResposta,
    OficinaCriar,
    OficinaResposta,
    OrcamentoAtualizar,
    OrcamentoCriar,
    OrcamentoDetalheResposta,
    OrcamentoResposta,
    OrcamentoResumoResposta,
    RenovacaoEntrada,
    StatusResposta,
    Texto,
    TokenResposta,
    UsuarioCriar,
    UsuarioResposta,
    VeiculoAtualizar,
    VeiculoCriar,
    VeiculoResposta,
)
from api.seguranca import (
    criar_token,
    gerar_hash,
    hash_token_renovacao,
    ler_token,
    novo_token_renovacao,
    verificar_senha,
)

HASH_FALSO = gerar_hash("qualquer-coisa")
MSG_MANUTENCAO_REPETIDA = "Este orçamento já tem manutenção registrada."
MSG_ORCAMENTO_DECIDIDO = "Não é possível alterar este orçamento."
IdCaminho = Annotated[int, Path(gt=0, le=2147483647)]
Limite = Annotated[
    int,
    Query(
        ge=1,
        le=PAGINA_MAXIMA,
        description=f"Quantos itens devolver, de 1 a {PAGINA_MAXIMA}.",
    ),
]
Deslocamento = Annotated[
    int,
    Query(
        ge=0,
        le=DESLOCAMENTO_MAXIMO,
        description=(
            "Quantos itens pular antes da página. Menos itens que o limite "
            "na resposta = fim da lista."
        ),
    ),
]
COM_ACENTO = "áàâãäåéèêëíìîïóòôõöúùûüçñý"
SEM_ACENTO = "aaaaaaeeeeiiiiooooouuuucny"
DESCRICOES_ERRO = {
    401: "Token ausente, inválido ou expirado.",
    404: "Não encontrado ou de outro usuário.",
    409: "Conflito com o estado atual.",
}


def erros(*codigos):
    return {
        codigo: {"model": ErroResposta, "description": DESCRICOES_ERRO[codigo]}
        for codigo in codigos
    }


app = FastAPI(title=NOME_API, version=VERSAO_API)
app.add_exception_handler(RequestValidationError, validacao_sem_input)
esquema_bearer = HTTPBearer(
    description=(
        "Cole o access_token devolvido pelo POST /login. Ele vale 15 minutos; "
        "depois, troque o refresh_token por um par novo em POST /login/renovar."
    )
)


CABECALHOS_SEGURANCA = {
    "X-Content-Type-Options": "nosniff",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
}


class CorsPorOrigem:
    def __init__(self, app, origens):
        self.origens = frozenset(origens)
        self.publico = CORSMiddleware(
            app,
            allow_origins=["*"],
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            expose_headers=["Retry-After"],
            allow_credentials=False,
        )
        self.aplicativo = CORSMiddleware(
            app,
            allow_origins=sorted(self.origens),
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],
            allow_credentials=False,
        )

    async def __call__(self, scope, receive, send):
        origem = Headers(scope=scope).get("origin") if scope["type"] == "http" else None
        if origem in self.origens:
            await self.aplicativo(scope, receive, send)
        else:
            await self.publico(scope, receive, send)


app.add_middleware(CorsPorOrigem, origens=CORS_ORIGENS)


@app.middleware("http")
async def adicionar_cabecalhos_seguranca(request: Request, call_next):
    resposta = await call_next(request)
    for nome, valor in CABECALHOS_SEGURANCA.items():
        resposta.headers.setdefault(nome, valor)
    return resposta


@app.get("/", response_model=StatusResposta)
def get_status():
    return {"nome": NOME_API, "versao": VERSAO_API}


@app.get("/categorias", response_model=list[CategoriaResposta])
def get_categorias():
    with Session(engine) as session:
        return session.scalars(
            select(CategoriaItem).order_by(CategoriaItem.nome.collate("und-x-icu"))
        ).all()


def token_invalido():
    return HTTPException(
        status_code=401,
        detail="Token inválido.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def sessao_atual(
    credenciais: Annotated[HTTPAuthorizationCredentials, Depends(esquema_bearer)],
):
    dados_token = ler_token(credenciais.credentials)

    if dados_token is None:
        raise token_invalido()

    id_usuario, id_sessao = dados_token
    agora = datetime.now(UTC)

    with Session(engine) as session:
        sessao = session.scalars(
            select(Sessao).where(
                Sessao.id == id_sessao, Sessao.id_usuario == id_usuario
            )
        ).first()

    if sessao is None or not sessao_aberta(sessao.revogada_em, sessao.expira_em, agora):
        raise token_invalido()

    return id_usuario, id_sessao


SessaoAtual = Annotated[tuple[int, int], Depends(sessao_atual)]


def usuario_atual(sessao: SessaoAtual):
    return sessao[0]


IdUsuario = Annotated[int, Depends(usuario_atual)]


@app.get("/veiculos", response_model=list[VeiculoResposta], responses=erros(401))
def get_veiculos(
    id_usuario_validado: IdUsuario,
    limite: Limite = PAGINA_PADRAO,
    deslocamento: Deslocamento = 0,
):

    with Session(engine) as session:
        return session.scalars(
            select(Veiculo)
            .where(Veiculo.id_usuario == id_usuario_validado)
            .order_by(Veiculo.id)
            .limit(limite)
            .offset(deslocamento)
        ).all()


@app.get(
    "/veiculos/{id_veiculo}", response_model=VeiculoResposta, responses=erros(401, 404)
)
def get_id_veiculo(id_veiculo: IdCaminho, id_usuario_validado: IdUsuario):

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo).where(
                Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado
            )
        ).first()

        if veiculo:
            return veiculo

        else:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")


@app.get(
    "/veiculos/placa/{veiculo_placa}",
    response_model=list[VeiculoResposta],
    responses=erros(401, 404),
)
def get_veiculo_placa(
    veiculo_placa: Annotated[Texto, Path(max_length=10)], id_usuario_validado: IdUsuario
):

    placa_tratada = veiculo_placa.strip().upper()

    with Session(engine) as session:
        veiculos = session.scalars(
            select(Veiculo).where(
                Veiculo.placa == placa_tratada,
                Veiculo.id_usuario == id_usuario_validado,
            )
        ).all()
        if veiculos:
            return veiculos

        else:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")


@app.post(
    "/veiculos", response_model=VeiculoResposta, status_code=201, responses=erros(401)
)
def veiculo_criar(dados_veiculo: VeiculoCriar, id_usuario_validado: IdUsuario):

    with Session(engine) as session:
        veiculo_tratado = dados_veiculo.model_dump()

        if veiculo_tratado["placa"] is not None:
            veiculo_tratado["placa"] = veiculo_tratado["placa"].strip().upper()

        veiculo_novo = Veiculo(**veiculo_tratado, id_usuario=id_usuario_validado)

        session.add(veiculo_novo)
        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /veiculos", e)
            raise erro_422("Dados recusados pelo banco.") from None

        session.refresh(veiculo_novo)
        return veiculo_novo


@app.patch(
    "/veiculos/{id_veiculo}", response_model=VeiculoResposta, responses=erros(401, 404)
)
def veiculo_alterar(
    id_veiculo: IdCaminho,
    dados_veiculo: VeiculoAtualizar,
    id_usuario_validado: IdUsuario,
):

    with Session(engine) as session:
        veiculo_existente = session.scalars(
            select(Veiculo).where(
                Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado
            )
        ).first()

        if not veiculo_existente:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        campos_enviados = dados_veiculo.model_dump(exclude_unset=True)

        if "placa" in campos_enviados and campos_enviados["placa"] is not None:
            campos_enviados["placa"] = campos_enviados["placa"].strip().upper()

        for campo, valor in campos_enviados.items():
            setattr(veiculo_existente, campo, valor)

        if not ano_valido(
            veiculo_existente.ano_fabricacao, veiculo_existente.ano_modelo
        ):
            session.rollback()
            raise erro_422(
                "O ano do modelo deve ser igual ao de fabricação ou no máximo 1 ano maior",
                "ano_modelo",
            )

        if not combustivel_valido(
            veiculo_existente.combustivel, veiculo_existente.cilindrada
        ):
            session.rollback()
            raise erro_422("Veículo elétrico não tem cilindrada.", "cilindrada")

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("PATCH /veiculos", e)
            raise erro_422("Dados recusados pelo banco.") from None

        session.refresh(veiculo_existente)
        return veiculo_existente


@app.delete("/veiculos/{id_veiculo}", status_code=204, responses=erros(401, 404, 409))
def veiculo_delete(id_veiculo: IdCaminho, id_usuario_validado: IdUsuario):

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo).where(
                Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado
            )
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        session.delete(veiculo)

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("DELETE /veiculos", e)
            raise HTTPException(
                status_code=409,
                detail=(
                    "Veículo possui orçamentos ou manutenções vinculados. "
                    "Não é possível apagar o veículo."
                ),
            ) from None


@app.post(
    "/usuarios", response_model=UsuarioResposta, status_code=201, responses=erros(409)
)
def usuario_criar(dados_usuario: UsuarioCriar, request: Request):

    chave_ip = ("cadastro-ip", ip_do_cliente(request))

    espera = tentativas.tentar([(chave_ip, LIMITE_CADASTRO_IP, JANELA_CADASTRO)])
    if espera > 0:
        raise erro_429(espera)

    with Session(engine) as session:
        usuario_tratado = dados_usuario.model_dump()

        senha = usuario_tratado.pop("senha")
        usuario_tratado["senha_hash"] = gerar_hash(senha)
        usuario_tratado["email"] = usuario_tratado["email"].strip().lower()

        usuario_novo = Usuario(**usuario_tratado)

        session.add(usuario_novo)
        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /usuarios", e)
            raise HTTPException(
                status_code=409, detail="E-mail já cadastrado."
            ) from None

        session.refresh(usuario_novo)
        return usuario_novo


@app.post(
    "/login",
    response_model=TokenResposta,
    status_code=200,
    responses={
        401: {"model": ErroResposta, "description": "E-mail ou senha incorretos."}
    },
)
def usuario_login(dados_usuario: LoginEntrada, request: Request, response: Response):

    email = dados_usuario.email.strip().lower()
    chave_email = ("login-email", email)
    chave_ip = ("login-ip", ip_do_cliente(request))

    espera = tentativas.tentar(
        [
            (chave_email, LIMITE_LOGIN_EMAIL, JANELA_LOGIN),
            (chave_ip, LIMITE_LOGIN_IP, JANELA_LOGIN),
        ]
    )
    if espera > 0:
        raise erro_429(espera)

    with Session(engine) as session:
        usuario = session.scalars(select(Usuario).where(Usuario.email == email)).first()

    hash_conferir = usuario.senha_hash if usuario else HASH_FALSO
    senha_ok = verificar_senha(dados_usuario.senha, hash_conferir)

    if not usuario or not senha_ok:
        raise HTTPException(
            status_code=401,
            detail="E-mail ou senha incorretos.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    tentativas.limpar_chave(chave_email)
    tentativas.devolver(chave_ip)

    with Session(engine) as session:
        sessao_aberta_agora = abrir_sessao(session, usuario.id)

        if sessao_aberta_agora is None:
            raise HTTPException(
                status_code=401,
                detail="E-mail ou senha incorretos.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        session.commit()

    id_sessao, token_renovacao = sessao_aberta_agora
    response.headers["Cache-Control"] = "no-store"
    return resposta_tokens(usuario.id, id_sessao, token_renovacao)


def abrir_sessao(session, id_usuario):
    agora = datetime.now(UTC)
    existe = session.scalar(
        select(Usuario.id)
        .where(Usuario.id == id_usuario)
        .with_for_update(key_share=True)
    )
    if existe is None:
        return None

    session.execute(
        delete(Sessao).where(
            Sessao.id_usuario == id_usuario,
            (Sessao.revogada_em.is_not(None)) | (Sessao.expira_em <= agora),
        )
    )
    antigas = session.scalars(
        select(Sessao.id)
        .where(Sessao.id_usuario == id_usuario)
        .order_by(Sessao.id.desc())
        .offset(SESSOES_POR_USUARIO - 1)
    ).all()
    if antigas:
        session.execute(delete(Sessao).where(Sessao.id.in_(antigas)))

    expira_maximo_em = agora + timedelta(days=SESSAO_DIAS_MAXIMO)
    sessao = Sessao(
        id_usuario=id_usuario,
        expira_em=prazo_sem_uso(agora, expira_maximo_em, SESSAO_DIAS_SEM_USO),
        expira_maximo_em=expira_maximo_em,
    )
    session.add(sessao)
    session.flush()

    token_renovacao = novo_token_renovacao()
    session.add(
        TokenRenovacao(id_sessao=sessao.id, hash=hash_token_renovacao(token_renovacao))
    )
    return sessao.id, token_renovacao


def resposta_tokens(id_usuario, id_sessao, token_renovacao):
    return {
        "access_token": criar_token(id_usuario, id_sessao),
        "refresh_token": token_renovacao,
        "token_type": "bearer",
        "expires_in": JWT_EXPIRA_EM_MINUTOS * 60,
    }


def sessao_invalida():
    return HTTPException(status_code=401, detail="Sessão inválida.")


@app.post(
    "/login/renovar",
    response_model=TokenResposta,
    status_code=200,
    responses={401: {"model": ErroResposta, "description": "Sessão inválida."}},
)
def renovar_sessao(
    dados_renovacao: RenovacaoEntrada, request: Request, response: Response
):

    chave_ip = ("renovacao-ip", ip_do_cliente(request))

    espera = tentativas.tentar([(chave_ip, LIMITE_RENOVACAO_IP, JANELA_RENOVACAO)])
    if espera > 0:
        raise erro_429(espera)

    hash_recebido = hash_token_renovacao(dados_renovacao.refresh_token)

    with Session(engine) as session:
        id_sessao = session.scalar(
            select(TokenRenovacao.id_sessao).where(TokenRenovacao.hash == hash_recebido)
        )
        if id_sessao is None:
            raise sessao_invalida()

        sessao = session.scalars(
            select(Sessao).where(Sessao.id == id_sessao).with_for_update()
        ).first()
        token = session.scalars(
            select(TokenRenovacao).where(
                TokenRenovacao.hash == hash_recebido,
                TokenRenovacao.id_sessao == id_sessao,
            )
        ).first()
        agora = datetime.now(UTC)

        if (
            sessao is None
            or token is None
            or not sessao_aberta(sessao.revogada_em, sessao.expira_em, agora)
        ):
            raise sessao_invalida()

        if token.usado_em is not None:
            sessao.revogada_em = agora
            session.commit()
            avisar_reuso_sessao(id_sessao)
            raise sessao_invalida()

        token.usado_em = agora
        sessao.expira_em = prazo_sem_uso(
            agora, sessao.expira_maximo_em, SESSAO_DIAS_SEM_USO
        )
        token_renovacao = novo_token_renovacao()
        session.add(
            TokenRenovacao(
                id_sessao=id_sessao, hash=hash_token_renovacao(token_renovacao)
            )
        )
        id_usuario = sessao.id_usuario
        session.commit()

    tentativas.devolver(chave_ip)
    response.headers["Cache-Control"] = "no-store"
    return resposta_tokens(id_usuario, id_sessao, token_renovacao)


@app.post("/logout", status_code=204, responses=erros(401))
def logout(sessao: SessaoAtual):

    id_usuario, id_sessao = sessao

    with Session(engine) as session:
        session.execute(
            update(Sessao)
            .where(
                Sessao.id == id_sessao,
                Sessao.id_usuario == id_usuario,
                Sessao.revogada_em.is_(None),
            )
            .values(revogada_em=datetime.now(UTC))
        )
        session.commit()


@app.get("/usuarios/me", response_model=UsuarioResposta, responses=erros(401))
def get_usuario_me(id_usuario_validado: IdUsuario):

    with Session(engine) as session:
        usuario = session.get(Usuario, id_usuario_validado)

        if usuario is None:
            raise HTTPException(
                status_code=401,
                detail="Token inválido.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        return usuario


def apagar_dados_da_conta(session, id_usuario):
    veiculos = select(Veiculo.id).where(Veiculo.id_usuario == id_usuario)
    session.execute(veiculos.with_for_update())

    orcamentos = select(Orcamento.id).where(Orcamento.id_veiculo.in_(veiculos))
    session.execute(orcamentos.with_for_update())

    session.execute(delete(Manutencao).where(Manutencao.id_veiculo.in_(veiculos)))
    session.execute(
        delete(ItemOrcamento).where(ItemOrcamento.id_orcamento.in_(orcamentos))
    )
    session.execute(delete(Orcamento).where(Orcamento.id.in_(orcamentos)))
    session.execute(delete(Veiculo).where(Veiculo.id_usuario == id_usuario))
    session.execute(delete(Oficina).where(Oficina.id_usuario == id_usuario))
    session.execute(delete(Usuario).where(Usuario.id == id_usuario))


@app.delete(
    "/usuarios/me",
    status_code=204,
    responses={
        **erros(401, 409),
        403: {"model": ErroResposta, "description": "Senha incorreta."},
    },
)
def usuario_apagar(dados_conta: ContaApagar, id_usuario_validado: IdUsuario):

    chave_conta = ("exclusao-conta", id_usuario_validado)

    espera = tentativas.tentar([(chave_conta, LIMITE_EXCLUSAO_CONTA, JANELA_EXCLUSAO)])
    if espera > 0:
        raise erro_429(espera)

    with Session(engine) as session:
        senha_hash = session.scalar(
            select(Usuario.senha_hash).where(Usuario.id == id_usuario_validado)
        )

    if senha_hash is None:
        raise token_invalido()

    if not verificar_senha(dados_conta.senha, senha_hash):
        raise HTTPException(status_code=403, detail="Senha incorreta.")

    with Session(engine) as session:
        usuario = session.scalar(
            select(Usuario.id)
            .where(Usuario.id == id_usuario_validado)
            .with_for_update()
        )

        if usuario is None:
            raise token_invalido()

        try:
            apagar_dados_da_conta(session, usuario)
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("DELETE /usuarios/me", e)
            raise HTTPException(
                status_code=409,
                detail="Não foi possível apagar a conta agora. Tente de novo.",
            ) from None


@app.post(
    "/oficinas", response_model=OficinaResposta, status_code=201, responses=erros(401)
)
def oficina_criar(dados_oficina: OficinaCriar, id_usuario_validado: IdUsuario):

    with Session(engine) as session:
        oficina = Oficina(**dados_oficina.model_dump(), id_usuario=id_usuario_validado)

        session.add(oficina)
        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /oficinas", e)
            raise erro_422("Dados recusados pelo banco.") from None

        session.refresh(oficina)
        return oficina


@app.get("/oficinas", response_model=list[OficinaResposta], responses=erros(401))
def get_oficinas(
    id_usuario_validado: IdUsuario,
    limite: Limite = PAGINA_PADRAO,
    deslocamento: Deslocamento = 0,
):

    with Session(engine) as session:
        return session.scalars(
            select(Oficina)
            .where(Oficina.id_usuario == id_usuario_validado)
            .order_by(Oficina.nome.collate("und-x-icu"), Oficina.id)
            .limit(limite)
            .offset(deslocamento)
        ).all()


@app.post(
    "/veiculos/{id_veiculo}/orcamentos",
    response_model=OrcamentoResposta,
    status_code=201,
    responses=erros(401, 404),
)
def orcamento_criar(
    dados_orcamento: OrcamentoCriar, id_veiculo: IdCaminho, id_usuario: IdUsuario
):

    dados = dados_orcamento.model_dump()

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo)
            .where(Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario)
            .with_for_update(read=True, key_share=True)
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        oficina = session.scalars(
            select(Oficina).where(
                Oficina.id == dados.pop("id_oficina"), Oficina.id_usuario == id_usuario
            )
        ).first()

        if oficina is None:
            raise erro_422("Oficina inválida.", "id_oficina")

        orcamento = Orcamento(id_veiculo=veiculo.id, id_oficina=oficina.id, **dados)

        session.add(orcamento)

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /orcamentos", e)
            raise erro_422("Oficina inválida.", "id_oficina") from None

        session.refresh(orcamento)
        return orcamento


def buscar_orcamento_do_usuario(
    session: Session,
    id_veiculo: int,
    id_orcamento: int,
    id_usuario: int,
    travar: bool = False,
) -> Orcamento | None:

    consulta = (
        select(Orcamento)
        .join(Veiculo)
        .where(
            Orcamento.id == id_orcamento,
            Orcamento.id_veiculo == id_veiculo,
            Veiculo.id_usuario == id_usuario,
        )
    )

    if travar:
        consulta = consulta.with_for_update(of=Orcamento)

    return session.scalars(consulta).first()


def item_resposta(item: ItemOrcamento) -> dict:

    return {
        "id": item.id,
        "id_categoria": item.id_categoria,
        "descricao": item.descricao,
        "tipo": item.tipo,
        "quantidade": item.quantidade,
        "valor_unitario": item.valor_unitario,
        "subtotal": calcular_subtotal(item.quantidade, item.valor_unitario),
    }


def montar_itens(session: Session, orcamento: Orcamento) -> list[dict]:

    itens_orcamento = session.scalars(
        select(ItemOrcamento)
        .where(ItemOrcamento.id_orcamento == orcamento.id)
        .order_by(ItemOrcamento.id)
    ).all()

    itens = []
    for item in itens_orcamento:
        itens.append(item_resposta(item))

    return itens


@app.get(
    "/veiculos/{id_veiculo}/orcamentos",
    response_model=list[OrcamentoResumoResposta],
    responses=erros(401, 404),
)
def get_orcamentos(
    id_veiculo: IdCaminho,
    id_usuario_validado: IdUsuario,
    limite: Limite = PAGINA_PADRAO,
    deslocamento: Deslocamento = 0,
):

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo).where(
                Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado
            )
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        pagina = (
            select(Orcamento.id)
            .where(Orcamento.id_veiculo == veiculo.id)
            .order_by(Orcamento.data_emissao.desc(), Orcamento.id.desc())
            .limit(limite)
            .offset(deslocamento)
            .subquery()
        )

        linhas = session.execute(
            select(Orcamento, ItemOrcamento.quantidade, ItemOrcamento.valor_unitario)
            .join(pagina, pagina.c.id == Orcamento.id)
            .outerjoin(ItemOrcamento, ItemOrcamento.id_orcamento == Orcamento.id)
            .order_by(Orcamento.data_emissao.desc(), Orcamento.id.desc())
        ).all()

        resumo = {}
        for orcamento, quantidade, valor_unitario in linhas:
            _, subtotais = resumo.setdefault(orcamento.id, (orcamento, []))
            if quantidade is not None:
                subtotais.append(calcular_subtotal(quantidade, valor_unitario))

        return [
            {
                **OrcamentoResposta.model_validate(orcamento).model_dump(),
                "total": calcular_total(subtotais),
            }
            for orcamento, subtotais in resumo.values()
        ]


@app.get(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
    response_model=OrcamentoDetalheResposta,
    responses=erros(401, 404),
)
def get_orcamento_id(
    id_veiculo: IdCaminho, id_orcamento: IdCaminho, id_usuario: IdUsuario
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        itens = montar_itens(session, orcamento)

        subtotais = []
        for item in itens:
            subtotais.append(item["subtotal"])

        return {
            **OrcamentoResposta.model_validate(orcamento).model_dump(),
            "itens": itens,
            "total": calcular_total(subtotais),
        }


@app.post(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens",
    response_model=ItemOrcamentoResposta,
    status_code=201,
    responses=erros(401, 404, 409),
)
def item_criar(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    item_dados: ItemOrcamentoCriar,
    id_usuario: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        if orcamento.status != StatusOrcamentoEnum.PENDENTE:
            raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        categoria = session.get(CategoriaItem, item_dados.id_categoria)
        if not categoria:
            raise erro_422("Categoria inválida.", "id_categoria")

        dados = item_dados.model_dump()
        novo_item = ItemOrcamento(id_orcamento=orcamento.id, **dados)

        try:
            session.add(novo_item)
            session.commit()
            session.refresh(novo_item)
        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /itens", e)
            raise erro_422("Dados do item inválidos.") from None

        return item_resposta(novo_item)


@app.patch(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
    response_model=OrcamentoResposta,
    responses=erros(401, 404, 409),
)
def orcamento_alterar(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    dados_orcamento: OrcamentoAtualizar,
    id_usuario_validado: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario_validado, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        campos = dados_orcamento.model_dump(exclude_unset=True)
        novo_status = campos.pop("status", None)

        if not transicao_valida(orcamento.status, novo_status):
            raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        if novo_status == StatusOrcamentoEnum.APROVADO:
            tem_item = session.scalars(
                select(ItemOrcamento)
                .where(ItemOrcamento.id_orcamento == orcamento.id)
                .limit(1)
            ).first()

            if not tem_item:
                raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        if "id_oficina" in campos:
            oficina = session.scalars(
                select(Oficina).where(
                    Oficina.id == campos.pop("id_oficina"),
                    Oficina.id_usuario == id_usuario_validado,
                )
            ).first()

            if oficina is None:
                raise erro_422("Oficina inválida.", "id_oficina")

            orcamento.id_oficina = oficina.id

        for campo, valor in campos.items():
            setattr(orcamento, campo, valor)

        if novo_status is not None:
            orcamento.status = novo_status

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("PATCH /orcamentos", e)
            raise erro_422("Oficina inválida.", "id_oficina") from None

        session.refresh(orcamento)
        return orcamento


@app.delete(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}",
    status_code=204,
    responses=erros(401, 404, 409),
)
def orcamento_apagar(
    id_veiculo: IdCaminho, id_orcamento: IdCaminho, id_usuario_validado: IdUsuario
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario_validado, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        if orcamento.status != StatusOrcamentoEnum.PENDENTE:
            raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        session.execute(
            delete(ItemOrcamento).where(ItemOrcamento.id_orcamento == orcamento.id)
        )
        session.execute(delete(Orcamento).where(Orcamento.id == orcamento.id))

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("DELETE /orcamentos", e)
            raise HTTPException(
                status_code=409, detail=MSG_ORCAMENTO_DECIDIDO
            ) from None


def buscar_item_do_orcamento(
    session: Session, orcamento: Orcamento, id_item: int
) -> ItemOrcamento | None:

    return session.scalars(
        select(ItemOrcamento).where(
            ItemOrcamento.id == id_item, ItemOrcamento.id_orcamento == orcamento.id
        )
    ).first()


@app.patch(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens/{id_item}",
    response_model=ItemOrcamentoResposta,
    responses=erros(401, 404, 409),
)
def item_alterar(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    id_item: IdCaminho,
    item_dados: ItemOrcamentoAtualizar,
    id_usuario: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        item = buscar_item_do_orcamento(session, orcamento, id_item)

        if not item:
            raise HTTPException(status_code=404, detail="Item não encontrado.")

        if orcamento.status != StatusOrcamentoEnum.PENDENTE:
            raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        campos = item_dados.model_dump(exclude_unset=True)

        if "id_categoria" in campos and not session.get(
            CategoriaItem, campos["id_categoria"]
        ):
            raise erro_422("Categoria inválida.", "id_categoria")

        for campo, valor in campos.items():
            setattr(item, campo, valor)

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("PATCH /itens", e)
            raise erro_422("Dados do item inválidos.") from None

        session.refresh(item)
        return item_resposta(item)


@app.delete(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/itens/{id_item}",
    status_code=204,
    responses=erros(401, 404, 409),
)
def item_apagar(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    id_item: IdCaminho,
    id_usuario: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        item = buscar_item_do_orcamento(session, orcamento, id_item)

        if not item:
            raise HTTPException(status_code=404, detail="Item não encontrado.")

        if orcamento.status != StatusOrcamentoEnum.PENDENTE:
            raise HTTPException(status_code=409, detail=MSG_ORCAMENTO_DECIDIDO)

        session.execute(delete(ItemOrcamento).where(ItemOrcamento.id == item.id))

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("DELETE /itens", e)
            raise HTTPException(
                status_code=409, detail=MSG_ORCAMENTO_DECIDIDO
            ) from None


@app.get(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/alertas",
    response_model=list[AlertaResposta],
    responses=erros(401, 404),
)
def get_alertas(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    id_usuario_validado: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario_validado
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        itens = montar_itens(session, orcamento)

        tetos = {}
        linhas_teto = session.execute(
            select(PrecoReferencia.id_categoria, func.max(PrecoReferencia.valor_max))
            .where(PrecoReferencia.fonte == FontePrecoEnum.MANUAL)
            .group_by(PrecoReferencia.id_categoria)
        ).all()
        for id_categoria, teto in linhas_teto:
            tetos[id_categoria] = teto

        intervalos = {}
        for categoria in session.scalars(select(CategoriaItem)).all():
            intervalos[categoria.id] = (
                categoria.intervalo_km,
                categoria.intervalo_meses,
            )

        historico = []
        linhas_historico = session.execute(
            select(ItemOrcamento.id_categoria, Orcamento.data_emissao, Orcamento.km)
            .join(Orcamento)
            .where(
                Orcamento.id_veiculo == orcamento.id_veiculo,
                Orcamento.status == StatusOrcamentoEnum.APROVADO,
                Orcamento.id != orcamento.id,
                Orcamento.data_emissao <= orcamento.data_emissao,
            )
        ).all()
        linhas_sem_orcamento = session.execute(
            select(ManutencaoCategoria.id_categoria, Manutencao.data, Manutencao.km)
            .join(Manutencao)
            .where(
                Manutencao.id_veiculo == orcamento.id_veiculo,
                Manutencao.id_orcamento.is_(None),
                Manutencao.data <= orcamento.data_emissao,
            )
        ).all()
        for id_categoria, data_emissao, km in [
            *linhas_historico,
            *linhas_sem_orcamento,
        ]:
            historico.append(
                {"id_categoria": id_categoria, "data_emissao": data_emissao, "km": km}
            )

        return gerar_alertas(
            itens, tetos, historico, intervalos, orcamento.km, orcamento.data_emissao
        )


def chave_texto(texto):

    minusculo = func.lower(texto.collate("und-x-icu"))
    sem_acento = func.translate(minusculo, COM_ACENTO, SEM_ACENTO)
    return func.btrim(func.regexp_replace(sem_acento, r"\s+", " ", "g"))


@app.get(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/comparacao",
    response_model=list[ComparacaoItemResposta],
    responses=erros(401, 404),
)
def get_comparacao(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    id_usuario_validado: IdUsuario,
):

    with Session(engine) as session:
        orcamento = buscar_orcamento_do_usuario(
            session, id_veiculo, id_orcamento, id_usuario_validado
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        veiculo = session.get(Veiculo, orcamento.id_veiculo)
        itens = montar_itens(session, orcamento)

        categorias = set()
        for item in itens:
            if item["id_categoria"] not in CATEGORIAS_SEM_COMPARACAO:
                categorias.add(item["id_categoria"])

        comunidade = {}
        faixas = {}
        if categorias:
            linhas_comunidade = session.execute(
                select(
                    Veiculo.id_usuario,
                    ItemOrcamento.id_categoria,
                    ItemOrcamento.valor_unitario,
                )
                .join(Orcamento, ItemOrcamento.id_orcamento == Orcamento.id)
                .join(Veiculo, Orcamento.id_veiculo == Veiculo.id)
                .join(Usuario, Veiculo.id_usuario == Usuario.id)
                .where(
                    ItemOrcamento.id_categoria.in_(categorias),
                    Usuario.criado_em
                    < func.now() - timedelta(days=DIAS_CONTA_COMUNIDADE),
                    ItemOrcamento.valor_unitario > 0,
                    Orcamento.status == StatusOrcamentoEnum.APROVADO,
                    Orcamento.data_emissao
                    >= inicio_janela(date.today(), MESES_COMUNIDADE),
                    Veiculo.id_usuario != veiculo.id_usuario,
                    Veiculo.combustivel == veiculo.combustivel,
                    chave_texto(Veiculo.marca)
                    == chave_texto(literal(veiculo.marca, String)),
                    chave_texto(Veiculo.modelo)
                    == chave_texto(literal(veiculo.modelo, String)),
                )
            ).all()
            comunidade = referencia_comunidade(
                linhas_comunidade, MINIMO_USUARIOS_COMUNIDADE
            )

            linhas_faixa = session.execute(
                select(
                    PrecoReferencia.id_categoria,
                    func.min(PrecoReferencia.valor_min),
                    func.max(PrecoReferencia.valor_max),
                )
                .where(
                    PrecoReferencia.fonte == FontePrecoEnum.MANUAL,
                    PrecoReferencia.id_categoria.in_(categorias),
                )
                .group_by(PrecoReferencia.id_categoria)
            ).all()
            for id_categoria, valor_min, valor_max in linhas_faixa:
                faixas[id_categoria] = (valor_min, valor_max)

        return gerar_comparacao(itens, comunidade, faixas, CATEGORIAS_SEM_COMPARACAO)


@app.post(
    "/veiculos/{id_veiculo}/orcamentos/{id_orcamento}/manutencao",
    response_model=ManutencaoResposta,
    status_code=201,
    responses=erros(401, 404, 409),
)
def manutencao_criar(
    id_veiculo: IdCaminho,
    id_orcamento: IdCaminho,
    dados_manutencao: ManutencaoCriar,
    id_usuario_validado: IdUsuario,
):

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo)
            .where(Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado)
            .with_for_update(read=True, key_share=True)
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        orcamento = buscar_orcamento_do_usuario(
            session, veiculo.id, id_orcamento, id_usuario_validado, travar=True
        )

        if not orcamento:
            raise HTTPException(status_code=404, detail="Orçamento não encontrado.")

        if orcamento.status != StatusOrcamentoEnum.APROVADO:
            raise HTTPException(
                status_code=409, detail="Só orçamento aprovado gera manutenção."
            )

        ja_registrada = session.scalars(
            select(Manutencao.id).where(Manutencao.id_orcamento == orcamento.id)
        ).first()

        if ja_registrada:
            raise HTTPException(status_code=409, detail=MSG_MANUTENCAO_REPETIDA)

        if not data_manutencao_valida(dados_manutencao.data, orcamento.data_emissao):
            raise erro_422(
                "A data da manutenção não pode ser anterior à emissão do orçamento.",
                "data",
            )

        if not km_manutencao_valido(dados_manutencao.km, orcamento.km):
            raise erro_422(
                "O km da manutenção não pode ser menor que o km do orçamento.", "km"
            )

        manutencao = Manutencao(
            id_veiculo=orcamento.id_veiculo,
            id_orcamento=orcamento.id,
            **dados_manutencao.model_dump(),
        )
        session.add(manutencao)

        try:
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /manutencao", e)
            raise HTTPException(
                status_code=409, detail=MSG_MANUTENCAO_REPETIDA
            ) from None

        session.refresh(manutencao)
        return manutencao


@app.get(
    "/veiculos/{id_veiculo}/manutencoes",
    response_model=list[ManutencaoResposta],
    responses=erros(401, 404),
)
def get_manutencoes(
    id_veiculo: IdCaminho,
    id_usuario_validado: IdUsuario,
    limite: Limite = PAGINA_PADRAO,
    deslocamento: Deslocamento = 0,
):

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo).where(
                Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado
            )
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        manutencoes = session.scalars(
            select(Manutencao)
            .where(Manutencao.id_veiculo == veiculo.id)
            .order_by(Manutencao.data.desc(), Manutencao.id.desc())
            .limit(limite)
            .offset(deslocamento)
        ).all()

        categorias = {m.id: [] for m in manutencoes}
        for id_manutencao, id_categoria in session.execute(
            select(ManutencaoCategoria.id_manutencao, ManutencaoCategoria.id_categoria)
            .where(ManutencaoCategoria.id_manutencao.in_(list(categorias)))
            .order_by(ManutencaoCategoria.id_categoria)
        ):
            categorias[id_manutencao].append(id_categoria)

        return [manutencao_resposta(m, categorias[m.id]) for m in manutencoes]


def manutencao_resposta(manutencao, categorias):

    resposta = ManutencaoResposta.model_validate(manutencao)
    resposta.categorias = categorias
    return resposta


@app.post(
    "/veiculos/{id_veiculo}/manutencoes",
    response_model=ManutencaoResposta,
    status_code=201,
    responses=erros(401, 404),
)
def manutencao_avulsa_criar(
    id_veiculo: IdCaminho,
    dados_manutencao: ManutencaoAvulsaCriar,
    id_usuario_validado: IdUsuario,
):

    dados = dados_manutencao.model_dump()
    ids_categorias = sorted(dados.pop("categorias"))

    with Session(engine) as session:
        veiculo = session.scalars(
            select(Veiculo)
            .where(Veiculo.id == id_veiculo, Veiculo.id_usuario == id_usuario_validado)
            .with_for_update(read=True, key_share=True)
        ).first()

        if not veiculo:
            raise HTTPException(status_code=404, detail="Veículo não encontrado.")

        existentes = session.scalar(
            select(func.count())
            .select_from(CategoriaItem)
            .where(CategoriaItem.id.in_(ids_categorias))
        )

        if existentes != len(ids_categorias):
            raise erro_422("Categoria inválida.", "categorias")

        manutencao = Manutencao(id_veiculo=veiculo.id, **dados)

        try:
            session.add(manutencao)
            session.flush()
            session.add_all(
                ManutencaoCategoria(
                    id_manutencao=manutencao.id, id_categoria=id_categoria
                )
                for id_categoria in ids_categorias
            )
            session.commit()

        except IntegrityError as e:
            session.rollback()
            avisar_erro_banco("POST /manutencoes", e)
            raise erro_422("Categoria inválida.", "categorias") from None

        session.refresh(manutencao)
        return manutencao_resposta(manutencao, ids_categorias)


@app.delete(
    "/veiculos/{id_veiculo}/manutencoes/{id_manutencao}",
    status_code=204,
    responses=erros(401, 404),
)
def manutencao_apagar(
    id_veiculo: IdCaminho, id_manutencao: IdCaminho, id_usuario_validado: IdUsuario
):

    with Session(engine) as session:
        manutencao = session.scalars(
            select(Manutencao)
            .join(Veiculo, Veiculo.id == Manutencao.id_veiculo)
            .where(
                Manutencao.id == id_manutencao,
                Manutencao.id_veiculo == id_veiculo,
                Veiculo.id_usuario == id_usuario_validado,
            )
        ).first()

        if not manutencao:
            raise HTTPException(status_code=404, detail="Manutenção não encontrada.")

        session.execute(delete(Manutencao).where(Manutencao.id == manutencao.id))
        session.commit()
