import { useRouter } from 'expo-router';

import type { OficinaResposta } from '../../api/tipos';
import { Botao, Item, Tela } from '../../componentes/Formulario';
import { ListaPaginada } from '../../componentes/ListaPaginada';
import { useVoltar } from '../../dados/navegar';
import { useLista } from '../../dados/useLista';

export default function Oficinas() {
  const roteador = useRouter();
  const { voltar } = useVoltar();
  const oficinas = useLista<OficinaResposta>('/oficinas');

  return (
    <Tela titulo="Oficinas">
      <ListaPaginada
        lista={oficinas}
        vazia="Nenhuma oficina cadastrada."
        renderizar={(oficina) => (
          <Item
            titulo={oficina.nome}
            detalhe={[oficina.cidade, oficina.telefone].filter(Boolean).join(' · ') || undefined}
          />
        )}
      />
      <Botao texto="Nova oficina" aoTocar={() => roteador.push('/oficinas/nova')} />
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
    </Tela>
  );
}
