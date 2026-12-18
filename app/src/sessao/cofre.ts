import * as SecureStore from 'expo-secure-store';

const CHAVE = 'revisa.refresh_token';

export type Cofre = {
  ler(): Promise<string | null>;
  guardar(token: string): Promise<void>;
  apagar(): Promise<void>;
};

export const cofre: Cofre = {
  ler: () => SecureStore.getItemAsync(CHAVE),
  guardar: (token) => SecureStore.setItemAsync(CHAVE, token),
  apagar: () => SecureStore.deleteItemAsync(CHAVE),
};
