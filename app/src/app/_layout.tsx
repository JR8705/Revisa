import { Stack } from 'expo-router';

import { ProvedorSessao, useSessao } from '../sessao/contexto';

function Navegacao() {
  const { situacao } = useSessao();
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Screen name="index" />
      <Stack.Protected guard={situacao === 'dentro'}>
        <Stack.Screen name="inicio" />
      </Stack.Protected>
      <Stack.Protected guard={situacao === 'fora'}>
        <Stack.Screen name="login" />
        <Stack.Screen name="cadastro" />
      </Stack.Protected>
    </Stack>
  );
}

export default function Raiz() {
  return (
    <ProvedorSessao>
      <Navegacao />
    </ProvedorSessao>
  );
}
