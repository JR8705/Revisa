import { Redirect } from 'expo-router';
import { ActivityIndicator, View } from 'react-native';

import { Aviso, Botao, Tela } from '../componentes/Formulario';
import { useSessao } from '../sessao/contexto';

export default function Entrada() {
  const { situacao, aviso, tentarDeNovo } = useSessao();
  if (situacao === 'carregando') {
    return (
      <View style={{ flex: 1, justifyContent: 'center' }}>
        <ActivityIndicator size="large" />
      </View>
    );
  }
  if (situacao === 'erro') {
    return (
      <Tela titulo="Revisa">
        <Aviso texto={aviso} />
        <Botao texto="Tentar de novo" aoTocar={tentarDeNovo} />
      </Tela>
    );
  }
  return <Redirect href={situacao === 'dentro' ? '/inicio' : '/login'} />;
}
