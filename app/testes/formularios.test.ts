import { caminhoDaPagina, juntarPagina, lerId } from '../src/dados/pagina';
import { lerOficina } from '../src/oficinas/formulario';
import { detalheDoVeiculo } from '../src/veiculos/descrever';
import { formDeVeiculo, lerVeiculo } from '../src/veiculos/formulario';
import type { FormVeiculo } from '../src/veiculos/formulario';
import { veiculo } from './servidorApp';

function form(parte: Partial<FormVeiculo> = {}): FormVeiculo {
  return {
    ...formDeVeiculo(),
    marca: ' Fiat ',
    modelo: 'Argo',
    combustivel: 'FLEX',
    ano_fabricacao: '2020',
    ano_modelo: '2021',
    ...parte,
  };
}

describe('lerVeiculo', () => {
  test('monta o corpo só com o que foi preenchido', () => {
    expect(lerVeiculo(form())).toEqual({
      dados: {
        marca: 'Fiat',
        modelo: 'Argo',
        motor: null,
        combustivel: 'FLEX',
        cilindrada: null,
        turbo: false,
        ano_fabricacao: 2020,
        ano_modelo: 2021,
      },
    });
  });

  test('cilindrada com vírgula, placa e km', () => {
    const leitura = lerVeiculo(form({ cilindrada: '1,6', placa: ' abc1d23 ', km_atual: '45000', turbo: true }));
    expect(leitura.dados).toMatchObject({ cilindrada: '1.6', placa: 'abc1d23', km_atual: 45000, turbo: true });
  });

  test('limites aceitos: 1886, 2027, 6.000.000 km, 50 letras na marca', () => {
    expect(lerVeiculo(form({ ano_fabricacao: '1886', ano_modelo: '1886' })).erro).toBeUndefined();
    expect(lerVeiculo(form({ ano_fabricacao: '2026', ano_modelo: '2027' })).erro).toBeUndefined();
    expect(lerVeiculo(form({ km_atual: '6000000', marca: 'F'.repeat(50) })).erro).toBeUndefined();
  });

  test('placa em branco não vai no corpo (na edição, mantém a atual)', () => {
    expect(lerVeiculo(form({ placa: '   ' })).dados).not.toHaveProperty('placa');
  });

  test.each([
    [{ marca: 'F' }, 'Informe a marca (de 2 a 50 caracteres).'],
    [{ marca: 'F'.repeat(51) }, 'Informe a marca (de 2 a 50 caracteres).'],
    [{ modelo: ' ' }, 'Informe o modelo (de 2 a 80 caracteres).'],
    [{ modelo: 'M'.repeat(81) }, 'Informe o modelo (de 2 a 80 caracteres).'],
    [{ motor: 'm'.repeat(31) }, 'O motor tem no máximo 30 caracteres.'],
    [{ ano_fabricacao: '1885', ano_modelo: '1885' }, 'O ano precisa estar entre 1886 e 2027.'],
    [{ ano_fabricacao: '2027', ano_modelo: '2028' }, 'O ano precisa estar entre 1886 e 2027.'],
    [{ combustivel: null }, 'Escolha o combustível.'],
    [{ cilindrada: 'abc' }, 'Cilindrada inválida. Use, por exemplo, 1.6.'],
    [{ cilindrada: '0' }, 'Cilindrada inválida. Use, por exemplo, 1.6.'],
    [{ cilindrada: '1.66' }, 'Cilindrada inválida. Use, por exemplo, 1.6.'],
    [{ cilindrada: '1.6', combustivel: 'ELETRICO' }, 'Veículo elétrico não tem cilindrada.'],
    [{ ano_fabricacao: '20' }, 'Informe o ano de fabricação com 4 dígitos.'],
    [{ ano_modelo: '2O21' }, 'Informe o ano do modelo com 4 dígitos.'],
    [{ ano_modelo: '2022' }, 'O ano do modelo deve ser igual ao de fabricação ou no máximo 1 ano maior.'],
    [{ ano_modelo: '2019' }, 'O ano do modelo deve ser igual ao de fabricação ou no máximo 1 ano maior.'],
    [{ km_atual: '-5' }, 'Quilometragem inválida. Use só números, até 6.000.000.'],
    [{ km_atual: '12345678' }, 'Quilometragem inválida. Use só números, até 6.000.000.'],
    [{ km_atual: '6000001' }, 'Quilometragem inválida. Use só números, até 6.000.000.'],
    [{ placa: 'ABCDEFGHIJK' }, 'A placa tem no máximo 10 caracteres.'],
  ] as [Partial<FormVeiculo>, string][])('%j recusado: %s', (parte, erro) => {
    expect(lerVeiculo(form(parte))).toEqual({ erro });
  });

  test('o formulário de edição começa com os dados do veículo e a placa vazia', () => {
    expect(formDeVeiculo(veiculo(3, { motor: 'Firefly', cilindrada: '1.0' }))).toEqual({
      marca: 'Fiat',
      modelo: 'Argo 3',
      motor: 'Firefly',
      combustivel: 'FLEX',
      cilindrada: '1.0',
      turbo: false,
      placa: '',
      ano_fabricacao: '2020',
      ano_modelo: '2021',
      km_atual: '45000',
    });
  });
});

const TELEFONE = 'Telefone com 8 a 20 caracteres, só números, espaço, parênteses, + e -.';

describe('lerOficina', () => {
  test('telefone com parênteses, espaço, + e - é aceito', () => {
    expect(lerOficina({ nome: 'Zé', cidade: '', telefone: '+55 (41) 3333-4444' }).erro).toBeUndefined();
  });

  test('campos opcionais vazios viram null', () => {
    expect(lerOficina({ nome: ' Oficina do Zé ', cidade: ' ', telefone: '' })).toEqual({
      dados: { nome: 'Oficina do Zé', cidade: null, telefone: null },
    });
  });

  test.each([
    [{ nome: 'Z', cidade: '', telefone: '' }, 'Informe o nome da oficina (de 2 a 120 caracteres).'],
    [{ nome: 'Z'.repeat(121), cidade: '', telefone: '' }, 'Informe o nome da oficina (de 2 a 120 caracteres).'],
    [{ nome: 'Zé', cidade: 'X', telefone: '' }, 'A cidade precisa ter de 2 a 80 caracteres.'],
    [{ nome: 'Zé', cidade: 'C'.repeat(81), telefone: '' }, 'A cidade precisa ter de 2 a 80 caracteres.'],
    [{ nome: 'Zé', cidade: '', telefone: '1234' }, TELEFONE],
    [{ nome: 'Zé', cidade: '', telefone: '41 3333-4444 ramal 2' }, TELEFONE],
    [{ nome: 'Zé', cidade: '', telefone: '1'.repeat(21) }, TELEFONE],
  ])('%j recusado: %s', (dados, erro) => {
    expect(lerOficina(dados)).toEqual({ erro });
  });
});

describe('lerId', () => {
  test.each(['1', '42', '2147483647'])('%s é aceito', (valor) => {
    expect(lerId(valor)).toBe(Number(valor));
  });

  test.each([
    undefined,
    '',
    '0',
    '01',
    '-1',
    '1.5',
    'abc',
    '1/orcamentos',
    '1?limite=100',
    ' 1',
    '2147483648',
    '99999999999',
    'Infinity',
    ['1', '2'],
  ])('%j é recusado', (valor) => {
    expect(lerId(valor as string | string[] | undefined)).toBeNull();
  });
});

describe('paginação', () => {
  const ids = (...lista: number[]) => lista.map((id) => ({ id }));

  test('primeira página substitui, as seguintes somam; fim quando vem menos que o limite', () => {
    expect(juntarPagina(ids(1, 2), ids(3, 4), 0, 2)).toEqual({ itens: ids(3, 4), fim: false });
    expect(juntarPagina(ids(1, 2), ids(3, 4), 2, 2)).toEqual({ itens: ids(1, 2, 3, 4), fim: false });
    expect(juntarPagina(ids(1, 2), ids(3), 2, 2)).toEqual({ itens: ids(1, 2, 3), fim: true });
    expect(juntarPagina(ids(1, 2), [], 2, 2)).toEqual({ itens: ids(1, 2), fim: true });
  });

  test('item que reaparece na página seguinte (lista mudou entre as páginas) não duplica', () => {
    expect(juntarPagina(ids(1, 2), ids(2, 3), 2, 2)).toEqual({ itens: ids(1, 2, 3), fim: false });
  });

  test('caminho com limite e deslocamento', () => {
    expect(caminhoDaPagina('/veiculos', 40, 20)).toBe('/veiculos?limite=20&deslocamento=40');
  });
});

test('detalhe do veículo em português', () => {
  expect(detalheDoVeiculo(veiculo(1, { combustivel: 'ELETRICO', km_atual: 1234567 }))).toBe(
    '2020/2021 · Elétrico · 1.234.567 km',
  );
});
