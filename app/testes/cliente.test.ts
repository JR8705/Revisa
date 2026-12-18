import { ErroApi, ErroLimite, ErroRede, SessaoPerdida } from '../src/api/erros';
import { esperar, montar, resposta, tokens } from './apoio';

function servidorComum(rotacao = { n: 1 }, atrasoRenovacao = 0) {
  return async (c: { metodo: string; caminho: string; token: string | null; corpo: any }) => {
    if (c.caminho === '/login') {
      return resposta(200, tokens(1));
    }
    if (c.caminho === '/login/renovar') {
      await esperar(atrasoRenovacao);
      rotacao.n += 1;
      return resposta(200, tokens(rotacao.n));
    }
    if (c.caminho === '/logout') {
      return resposta(204);
    }
    return resposta(200, { token: c.token });
  };
}

describe('renovação em fila única', () => {
  test('vários pedidos sem token de acesso fazem uma renovação só', async () => {
    const t = montar(servidorComum({ n: 0 }, 20), 'renovacao-0');
    const respostas = await Promise.all([
      t.cliente.pedir('GET', '/a'),
      t.cliente.pedir('GET', '/b'),
      t.cliente.pedir('GET', '/c'),
    ]);
    expect(t.renovacoes()).toHaveLength(1);
    expect(t.renovacoes()[0].corpo).toEqual({ refresh_token: 'renovacao-0' });
    expect(respostas).toEqual([{ token: 'acesso-1' }, { token: 'acesso-1' }, { token: 'acesso-1' }]);
  });

  test('vários 401 juntos fazem uma renovação só e repetem com o token novo', async () => {
    const rotacao = { n: 1 };
    const comum = servidorComum(rotacao, 20);
    const t = montar(async (c) => {
      if (c.token === 'acesso-1') {
        await esperar(5);
        return resposta(401, { detail: 'Token inválido.' });
      }
      return comum(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const respostas = await Promise.all([
      t.cliente.pedir('GET', '/a'),
      t.cliente.pedir('GET', '/b'),
      t.cliente.pedir('GET', '/c'),
    ]);
    expect(t.renovacoes()).toHaveLength(1);
    expect(t.renovacoes()[0].corpo).toEqual({ refresh_token: 'renovacao-1' });
    expect(respostas).toEqual([{ token: 'acesso-2' }, { token: 'acesso-2' }, { token: 'acesso-2' }]);
    expect(t.cofre.atual()).toBe('renovacao-2');
  });

  test('pedido que começa durante uma renovação já sai com o token novo', async () => {
    const comum = servidorComum({ n: 1 }, 20);
    const t = montar(async (c) =>
      c.token === 'acesso-1' && c.caminho === '/a' ? resposta(401, { detail: 'Token inválido.' }) : comum(c),
    );
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const primeiro = t.cliente.pedir('GET', '/a');
    await esperar(5);
    const segundo = t.cliente.pedir('GET', '/b');
    await Promise.all([primeiro, segundo]);
    expect(t.chamadas.filter((c) => c.caminho === '/b').map((c) => c.token)).toEqual(['acesso-2']);
  });

  test('401 que chega depois de outra renovação repete sem renovar de novo', async () => {
    const comum = servidorComum();
    const t = montar(async (c) => {
      if (c.token === 'acesso-1' && c.caminho === '/lento') {
        await esperar(30);
        return resposta(401, { detail: 'Token inválido.' });
      }
      if (c.token === 'acesso-1') {
        return resposta(401, { detail: 'Token inválido.' });
      }
      return comum(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const respostas = await Promise.all([t.cliente.pedir('GET', '/lento'), t.cliente.pedir('GET', '/rapido')]);
    expect(t.renovacoes()).toHaveLength(1);
    expect(respostas).toEqual([{ token: 'acesso-2' }, { token: 'acesso-2' }]);
  });

  test('401 tardio durante uma segunda renovação espera o token novo', async () => {
    const estado = { n: 1, expirado: false };
    const t = montar(async (c) => {
      if (c.caminho === '/login') {
        return resposta(200, tokens(1));
      }
      if (c.caminho === '/login/renovar') {
        await esperar(estado.n === 1 ? 0 : 100);
        estado.n += 1;
        return resposta(200, tokens(estado.n));
      }
      if (c.token === 'acesso-1') {
        await esperar(c.caminho === '/lento' ? 50 : 0);
        return resposta(401, { detail: 'Token inválido.' });
      }
      if (c.token === 'acesso-2' && estado.expirado) {
        return resposta(401, { detail: 'Token inválido.' });
      }
      return resposta(200, { token: c.token });
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const lento = t.cliente.pedir('GET', '/lento');
    await t.cliente.pedir('GET', '/rapido');
    estado.expirado = true;
    t.avancar(900);
    const outro = t.cliente.pedir('GET', '/c');
    expect(await lento).toEqual({ token: 'acesso-3' });
    expect(await outro).toEqual({ token: 'acesso-3' });
    expect(t.perdas.total).toBe(0);
  });

  test('guarda o token de renovação novo antes de repetir o pedido', async () => {
    const t = montar(async (c) => {
      if (c.token === 'acesso-1') {
        return resposta(401, { detail: 'Token inválido.' });
      }
      return servidorComum()(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await t.cliente.pedir('GET', '/a');
    const guardar = t.linha.indexOf('guardar renovacao-2');
    const repetido = t.linha.indexOf('GET /a acesso-2');
    expect(guardar).toBeGreaterThan(-1);
    expect(repetido).toBeGreaterThan(guardar);
  });

  test('renova antes do pedido quando o token de acesso venceu', async () => {
    const t = montar(servidorComum());
    await t.cliente.entrar('a@b.com', 'senha-boa');
    t.avancar(900);
    expect(await t.cliente.pedir('GET', '/a')).toEqual({ token: 'acesso-2' });
    expect(t.chamadas.map((c) => c.caminho)).toEqual(['/login', '/login/renovar', '/a']);
  });
});

describe('renovação que falha', () => {
  test('sem resposta: sessão perdida, sem repetir a renovação', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/login/renovar') {
        throw new TypeError('Network request failed');
      }
      return resposta(200, {});
    }, 'renovacao-0');
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(SessaoPerdida);
    expect(t.renovacoes()).toHaveLength(1);
    expect(t.cofre.atual()).toBeNull();
    expect(t.perdas.total).toBe(1);
  });

  test('429 mantém o mesmo token e não manda para o login', async () => {
    let limite = true;
    const t = montar(async (c) => {
      if (c.caminho === '/login/renovar' && limite) {
        return resposta(429, { detail: 'Muitas tentativas.' }, { 'Retry-After': '30' });
      }
      return servidorComum({ n: 0 })(c);
    }, 'renovacao-0');
    const erro = await t.cliente.pedir('GET', '/a').catch((e) => e);
    expect(erro).toBeInstanceOf(ErroLimite);
    expect((erro as ErroLimite).segundos).toBe(30);
    expect(t.cofre.atual()).toBe('renovacao-0');
    expect(t.perdas.total).toBe(0);
    limite = false;
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(ErroLimite);
    expect(t.renovacoes()).toHaveLength(1);
    t.avancar(30);
    expect(await t.cliente.pedir('GET', '/a')).toEqual({ token: 'acesso-1' });
    expect(t.renovacoes().map((c) => c.corpo.refresh_token)).toEqual(['renovacao-0', 'renovacao-0']);
  });

  test.each([
    [401, { detail: 'Sessão inválida.' }],
    [422, { detail: [{ msg: 'String should have at least 43 characters' }] }],
    [500, undefined],
  ])('resposta %i na renovação: sessão perdida e cofre vazio', async (status, corpo) => {
    const t = montar(async (c) =>
      c.caminho === '/login/renovar' ? resposta(status, corpo) : resposta(200, {}),
      'renovacao-0',
    );
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(SessaoPerdida);
    expect(t.cofre.atual()).toBeNull();
    expect(t.perdas.total).toBe(1);
    expect(t.chamadas.map((c) => c.caminho)).toEqual(['/login/renovar']);
  });

  test('200 sem corpo legível na renovação: sessão perdida', async () => {
    const t = montar(async (c) =>
      c.caminho === '/login/renovar' ? resposta(200) : resposta(200, {}),
      'renovacao-0',
    );
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(SessaoPerdida);
    expect(t.cofre.atual()).toBeNull();
  });

  test('401 de novo depois de renovar: sessão perdida', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/login' || c.caminho === '/login/renovar') {
        return servidorComum()(c);
      }
      return resposta(401, { detail: 'Token inválido.' });
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(SessaoPerdida);
    expect(t.renovacoes()).toHaveLength(1);
    expect(t.cofre.atual()).toBeNull();
  });

  test('sem token guardado: sessão perdida sem chamar a API', async () => {
    const t = montar(servidorComum());
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(SessaoPerdida);
    expect(t.chamadas).toHaveLength(0);
  });
});

describe('pedidos comuns', () => {
  test('queda de rede num pedido comum não derruba a sessão', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/a') {
        throw new TypeError('Network request failed');
      }
      return servidorComum()(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await expect(t.cliente.pedir('GET', '/a')).rejects.toBeInstanceOf(ErroRede);
    expect(t.cofre.atual()).toBe('renovacao-1');
    expect(t.perdas.total).toBe(0);
  });

  test('erro da API vira ErroApi com a mensagem do detail', async () => {
    const t = montar(async (c) =>
      c.caminho === '/a' ? resposta(404, { detail: 'Veículo não encontrado.' }) : servidorComum()(c),
    );
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const erro = (await t.cliente.pedir('GET', '/a').catch((e) => e)) as ErroApi;
    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro.status).toBe(404);
    expect(erro.message).toBe('Veículo não encontrado.');
  });

  test('o token vai só no cabeçalho Authorization', async () => {
    const t = montar(servidorComum());
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await t.cliente.pedir('POST', '/a', { x: 1 });
    const pedido = t.chamadas[1];
    expect(pedido.token).toBe('acesso-1');
    expect(JSON.stringify(pedido.corpo)).not.toContain('acesso-1');
    expect(pedido.caminho).toBe('/a');
  });
});

describe('login e cadastro', () => {
  test('login errado não guarda nada', async () => {
    const t = montar(async () => resposta(401, { detail: 'E-mail ou senha inválidos.' }));
    const erro = await t.cliente.entrar('a@b.com', 'errada').catch((e) => e);
    expect(erro).toBeInstanceOf(ErroApi);
    expect(erro.message).toBe('E-mail ou senha inválidos.');
    expect(t.cofre.atual()).toBeNull();
  });

  test('429 no login informa a espera', async () => {
    const t = montar(async () => resposta(429, { detail: 'Muitas tentativas.' }, { 'Retry-After': '120' }));
    const erro = await t.cliente.entrar('a@b.com', 'x').catch((e) => e);
    expect(erro).toBeInstanceOf(ErroLimite);
    expect(erro.segundos).toBe(120);
  });

  test('cadastro cria a conta e entra', async () => {
    const t = montar(async (c) =>
      c.caminho === '/usuarios' ? resposta(201, { id: 1, nome: 'A', email: 'a@b.com' }) : servidorComum()(c),
    );
    await t.cliente.cadastrar({ nome: 'A', email: 'a@b.com', senha: 'senha-boa' });
    expect(t.chamadas.map((c) => c.caminho)).toEqual(['/usuarios', '/login']);
    expect(t.cofre.atual()).toBe('renovacao-1');
  });

  test('cadastro com e-mail repetido não tenta entrar', async () => {
    const t = montar(async () => resposta(409, { detail: 'E-mail já cadastrado.' }));
    await expect(t.cliente.cadastrar({ nome: 'A', email: 'a@b.com', senha: 'senha-boa' })).rejects.toThrow(
      'E-mail já cadastrado.',
    );
    expect(t.chamadas).toHaveLength(1);
  });
});

describe('logout', () => {
  test('fecha a sessão na API e apaga o cofre', async () => {
    const t = montar(servidorComum());
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await t.cliente.sair();
    expect(t.linha.slice(-2)).toEqual(['POST /logout acesso-1', 'apagar']);
    expect(t.cofre.atual()).toBeNull();
  });

  test('token de acesso vencido: renova e repete o logout antes de apagar', async () => {
    const t = montar(async (c) =>
      c.caminho === '/logout' && c.token === 'acesso-1'
        ? resposta(401, { detail: 'Token inválido.' })
        : servidorComum()(c),
    );
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await t.cliente.sair();
    expect(t.linha.slice(-5)).toEqual([
      'POST /logout acesso-1',
      'POST /login/renovar renovacao-1',
      'guardar renovacao-2',
      'POST /logout acesso-2',
      'apagar',
    ]);
  });

  test('429 na renovação do logout mantém a sessão para tentar de novo', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/logout' && c.token === 'acesso-1') {
        return resposta(401, { detail: 'Token inválido.' });
      }
      if (c.caminho === '/login/renovar') {
        return resposta(429, {}, { 'Retry-After': '10' });
      }
      return servidorComum()(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await expect(t.cliente.sair()).rejects.toBeInstanceOf(ErroLimite);
    expect(t.cofre.atual()).toBe('renovacao-1');
  });

  test('sem rede no logout: mantém a sessão para tentar de novo', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/logout') {
        throw new TypeError('Network request failed');
      }
      return servidorComum()(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await expect(t.cliente.sair()).rejects.toBeInstanceOf(ErroRede);
    expect(t.cofre.atual()).toBe('renovacao-1');
  });

  test('erro do servidor no logout: mantém a sessão', async () => {
    const t = montar(async (c) => (c.caminho === '/logout' ? resposta(502) : servidorComum()(c)));
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await expect(t.cliente.sair()).rejects.toBeInstanceOf(ErroApi);
    expect(t.cofre.atual()).toBe('renovacao-1');
    expect(t.perdas.total).toBe(0);
  });

  test('sessão já fechada no servidor: o logout apaga o cofre sem erro', async () => {
    const t = montar(async (c) => {
      if (c.caminho === '/logout') {
        return resposta(401, { detail: 'Token inválido.' });
      }
      if (c.caminho === '/login/renovar') {
        return resposta(401, { detail: 'Sessão inválida.' });
      }
      return servidorComum()(c);
    });
    await t.cliente.entrar('a@b.com', 'senha-boa');
    await t.cliente.sair();
    expect(t.cofre.atual()).toBeNull();
  });

  test('logout espera a renovação em andamento e fecha a sessão nova', async () => {
    const comum = servidorComum({ n: 1 }, 20);
    const t = montar(async (c) =>
      c.token === 'acesso-1' && c.caminho === '/a' ? resposta(401, { detail: 'Token inválido.' }) : comum(c),
    );
    await t.cliente.entrar('a@b.com', 'senha-boa');
    const pedido = t.cliente.pedir('GET', '/a');
    await esperar(5);
    await t.cliente.sair();
    await pedido;
    expect(t.chamadas.filter((c) => c.caminho === '/logout').map((c) => c.token)).toEqual(['acesso-2']);
    expect(t.cofre.atual()).toBeNull();
  });
});
