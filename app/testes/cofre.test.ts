import * as SecureStore from 'expo-secure-store';

import { mensagemDoCorpo, segundosDeEspera } from '../src/api/erros';
import { cofre } from '../src/sessao/cofre';
import { cofre as cofreWeb } from '../src/sessao/cofre.web';

jest.mock('expo-secure-store', () => ({
  getItemAsync: jest.fn(async () => 'guardado'),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined),
}));

test('no celular o token de renovação vai para o SecureStore', async () => {
  await cofre.guardar('renovacao-1');
  expect(SecureStore.setItemAsync).toHaveBeenCalledWith('revisa.refresh_token', 'renovacao-1');
  expect(await cofre.ler()).toBe('guardado');
  await cofre.apagar();
  expect(SecureStore.deleteItemAsync).toHaveBeenCalledWith('revisa.refresh_token');
});

test('na web o token de renovação fica só na memória', async () => {
  expect(await cofreWeb.ler()).toBeNull();
  await cofreWeb.guardar('renovacao-1');
  expect(await cofreWeb.ler()).toBe('renovacao-1');
  await cofreWeb.apagar();
  expect(await cofreWeb.ler()).toBeNull();
  expect(SecureStore.setItemAsync).not.toHaveBeenCalled();
});

test.each([
  ['30', 30],
  ['2.5', 3],
  [null, 60],
  ['abc', 60],
  ['-5', 60],
  ['Infinity', 60],
])('Retry-After %p vira %p segundos', (valor, esperado) => {
  expect(segundosDeEspera(valor)).toBe(esperado);
});

test.each([
  [{ detail: 'Veículo não encontrado.' }, 'Veículo não encontrado.'],
  [{ detail: [{ msg: 'a' }, { msg: 'b' }] }, 'a\nb'],
  [{ detail: [{ x: 1 }] }, 'padrão'],
  [{ detail: 42 }, 'padrão'],
  ['<script>', 'padrão'],
  [null, 'padrão'],
])('mensagem do corpo %p', (corpo, esperado) => {
  expect(mensagemDoCorpo(corpo, 'padrão')).toBe(esperado);
});
