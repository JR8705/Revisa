import { lerData, lerDecimal, formatarData, formatarQuantidade, formatarReais, textoDeHoje } from '../src/dados/valores';
import { referenciasDoItem } from '../src/orcamentos/descrever';
import { formDeItem, formDeOrcamento, lerItem, lerOrcamento } from '../src/orcamentos/formulario';
import { item } from './orcamentosApi';

test.each([
  ['1', '1'],
  ['1,5', '1.5'],
  ['1.5', '1.5'],
  ['1.500', '1500'],
  ['1.500,90', '1500.90'],
  ['1.234.567,8', '1234567.8'],
  ['0,50', '0.50'],
  ['007', '7'],
  ['99999999,99', '99999999.99'],
])('lerDecimal(%s) = %s', (texto, esperado) => {
  expect(lerDecimal(texto)).toBe(esperado);
});

test.each(['', 'abc', '-1', '1,234', '0.500', '1.50.0', '1,5,0', '1e3', 'Infinity', 'NaN', '100000000', 'R$ 10'])(
  'lerDecimal recusa "%s"',
  (texto) => {
    expect(lerDecimal(texto)).toBeNull();
  },
);

test('formata dinheiro e quantidade sem passar por float', () => {
  expect(formatarReais('0.00')).toBe('R$ 0,00');
  expect(formatarReais('2146.00')).toBe('R$ 2.146,00');
  expect(formatarReais('12345678901234.5')).toBe('R$ 12.345.678.901.234,50');
  expect(formatarQuantidade('4.00')).toBe('4');
  expect(formatarQuantidade('10')).toBe('10');
  expect(formatarQuantidade('3.50')).toBe('3,5');
});

test('datas: dia/mês/ano, reais e nunca no futuro', () => {
  const hoje = new Date(2026, 11, 22);
  expect(lerData('22/12/2026', hoje)).toBe('2026-12-22');
  expect(lerData('05012026', hoje)).toBe('2026-01-05');
  expect(lerData('23/12/2026', hoje)).toBeNull();
  expect(lerData('31/02/2026', hoje)).toBeNull();
  expect(lerData('2026-12-22', hoje)).toBeNull();
  expect(lerData('1/2/2026', hoje)).toBeNull();
  expect(lerData('01/01/0026', hoje)).toBeNull();
  expect(formatarData('2026-01-05')).toBe('05/01/2026');
  expect(textoDeHoje(hoje)).toBe('22/12/2026');
});

test('orçamento: oficina, data e km são obrigatórios', () => {
  const form = { id_oficina: 3, data: '05/01/2026', km: '31000' };
  expect(lerOrcamento(form)).toEqual({ dados: { id_oficina: 3, data_emissao: '2026-01-05', km: 31000 } });
  expect(lerOrcamento({ ...form, id_oficina: null }).erro).toBe('Escolha a oficina.');
  expect(lerOrcamento({ ...form, data: '' }).erro).toBeDefined();
  expect(lerOrcamento({ ...form, km: '' }).erro).toBeDefined();
  expect(lerOrcamento({ ...form, km: '6000001' }).erro).toBeDefined();
  expect(lerOrcamento({ ...form, km: '-1' }).erro).toBeDefined();
  expect(formDeOrcamento().km).toBe('');
});

test('item: valida os campos e manda os números como texto', () => {
  const form = { id_categoria: 2, descricao: ' Óleo ', tipo: 'PECA' as const, quantidade: '4', valor_unitario: '1.250,90' };
  expect(lerItem(form)).toEqual({
    dados: { id_categoria: 2, descricao: 'Óleo', tipo: 'PECA', quantidade: '4', valor_unitario: '1250.90' },
  });
  expect(lerItem({ ...form, tipo: null }).erro).toBeDefined();
  expect(lerItem({ ...form, id_categoria: null }).erro).toBeDefined();
  expect(lerItem({ ...form, descricao: '  ' }).erro).toBeDefined();
  expect(lerItem({ ...form, descricao: 'a'.repeat(256) }).erro).toBeDefined();
  expect(lerItem({ ...form, quantidade: '0' }).erro).toBeDefined();
  expect(lerItem({ ...form, valor_unitario: '' }).erro).toBeDefined();
  expect(lerItem({ ...form, valor_unitario: '0' }).dados?.valor_unitario).toBe('0');
});

test('editar item sem mexer devolve os mesmos valores', () => {
  const atual = item(1, { quantidade: '1500.00', valor_unitario: '2500.00' });
  expect(lerItem(formDeItem(atual)).dados).toMatchObject({ quantidade: '1500', valor_unitario: '2500.00' });
});

test('referências de preço: mercado e comunidade', () => {
  const base = { ...item(1), comunidade: null, mercado: null };
  expect(referenciasDoItem(base)).toEqual([]);
  const comunidade = { mediana: '100.00', usuarios: 6, diferenca_percentual: '-12.5' };
  expect(referenciasDoItem({ ...base, comunidade, mercado: { valor_min: '80.00', valor_max: '120.00' } })).toEqual([
    'Mercado: de R$ 80,00 a R$ 120,00',
    'Comunidade (6 usuários): mediana R$ 100,00, este item está 12,5% abaixo',
  ]);
  expect(referenciasDoItem({ ...base, comunidade: { ...comunidade, diferenca_percentual: '0.0' } })[0]).toContain(
    'este item está igual',
  );
});
