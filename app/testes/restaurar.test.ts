import { ErroApi, ErroLimite, ErroRede, SessaoPerdida } from '../src/api/erros';
import { restaurarSessao } from '../src/sessao/restaurar';

function clienteFalso(guardado: boolean, pedir: () => Promise<unknown>) {
  return {
    temSessaoGuardada: async () => guardado,
    pedir: pedir as never,
  };
}

test('sem token guardado: tela de login, sem chamar a API', async () => {
  const pedir = jest.fn();
  expect(await restaurarSessao(clienteFalso(false, pedir))).toEqual({ situacao: 'fora' });
  expect(pedir).not.toHaveBeenCalled();
});

test('token válido: entra com o usuário', async () => {
  const usuario = { id: 1, nome: 'A', email: 'a@b.com' };
  expect(await restaurarSessao(clienteFalso(true, async () => usuario))).toEqual({ situacao: 'dentro', usuario });
});

test('sessão perdida: tela de login', async () => {
  const resultado = await restaurarSessao(
    clienteFalso(true, async () => {
      throw new SessaoPerdida();
    }),
  );
  expect(resultado).toEqual({ situacao: 'fora' });
});

test.each([
  ['429', new ErroLimite(30), 'Muitas tentativas. Tente de novo em 30 s.'],
  ['sem rede', new ErroRede(), 'Sem resposta do servidor. Confira a conexão e tente de novo.'],
  ['erro do servidor', new ErroApi(502, 'Não foi possível concluir o pedido.'), 'Não foi possível concluir o pedido.'],
])('%s ao abrir: aviso para tentar de novo, sem mandar para o login', async (_nome, erro, aviso) => {
  const resultado = await restaurarSessao(
    clienteFalso(true, async () => {
      throw erro;
    }),
  );
  expect(resultado).toEqual({ situacao: 'erro', aviso });
});
