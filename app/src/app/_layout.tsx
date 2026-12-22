import { Stack } from 'expo-router';

import { Aviso, Botao, Carregando, Tela } from '../componentes/Formulario';
import { ProvedorSessao, useSessao } from '../sessao/contexto';

function Navegacao() {
  const { situacao, aviso, tentarDeNovo } = useSessao();
  if (situacao === 'carregando') {
    return <Carregando />;
  }
  if (situacao === 'erro') {
    return (
      <Tela titulo="Revisa">
        <Aviso texto={aviso} />
        <Botao texto="Tentar de novo" aoTocar={tentarDeNovo} />
      </Tela>
    );
  }
  const dentro = situacao === 'dentro';
  return (
    <Stack screenOptions={{ headerShown: false }}>
      <Stack.Protected guard={dentro}>
        <Stack.Screen name="index" />
        <Stack.Screen name="veiculos/novo" />
        <Stack.Screen name="veiculos/[id]/index" />
        <Stack.Screen name="veiculos/[id]/orcamentos/index" />
        <Stack.Screen name="veiculos/[id]/orcamentos/novo" />
        <Stack.Screen name="veiculos/[id]/orcamentos/[orcamento]/index" />
        <Stack.Screen name="veiculos/[id]/orcamentos/[orcamento]/editar" />
        <Stack.Screen name="veiculos/[id]/orcamentos/[orcamento]/itens/novo" />
        <Stack.Screen name="veiculos/[id]/orcamentos/[orcamento]/itens/[item]" />
        <Stack.Screen name="oficinas/index" />
        <Stack.Screen name="oficinas/nova" />
      </Stack.Protected>
      <Stack.Protected guard={!dentro}>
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
