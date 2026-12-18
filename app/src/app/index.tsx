import { useRouter } from 'expo-router';
import { Text } from 'react-native';

import type { VeiculoResposta } from '../api/tipos';
import { Aviso, Botao, Item, Subtitulo, Tela } from '../componentes/Formulario';
import { ListaPaginada } from '../componentes/ListaPaginada';
import { useEnvio } from '../dados/useEnvio';
import { useLista } from '../dados/useLista';
import { useSessao } from '../sessao/contexto';
import { detalheDoVeiculo, tituloDoVeiculo } from '../veiculos/descrever';

export default function Inicio() {
  const { usuario, sair } = useSessao();
  const roteador = useRouter();
  const veiculos = useLista<VeiculoResposta>('/veiculos');
  const saida = useEnvio();

  return (
    <Tela titulo={`Olá, ${usuario?.nome ?? ''}`}>
      <Text>{usuario?.email}</Text>
      <Subtitulo texto="Meus veículos" />
      <ListaPaginada
        lista={veiculos}
        vazia="Nenhum veículo cadastrado."
        renderizar={(veiculo) => (
          <Item
            titulo={tituloDoVeiculo(veiculo)}
            detalhe={detalheDoVeiculo(veiculo)}
            aoTocar={() => roteador.push({ pathname: '/veiculos/[id]', params: { id: String(veiculo.id) } })}
          />
        )}
      />
      <Botao texto="Novo veículo" aoTocar={() => roteador.push('/veiculos/novo')} />
      <Botao texto="Oficinas" variante="secundario" aoTocar={() => roteador.push('/oficinas')} />
      <Aviso texto={saida.aviso} />
      <Botao texto="Sair" variante="secundario" aoTocar={() => saida.enviar(sair)} ocupado={saida.ocupado} />
    </Tela>
  );
}
