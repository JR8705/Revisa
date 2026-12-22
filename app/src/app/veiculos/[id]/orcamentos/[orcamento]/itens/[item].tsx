import { useLocalSearchParams } from 'expo-router';

import { Estado } from '../../../../../../componentes/Estado';
import { useVoltar } from '../../../../../../dados/navegar';
import { lerId } from '../../../../../../dados/pagina';
import { TelaItem } from '../../../../../../orcamentos/TelaItem';

export default function EditarItem() {
  const params = useLocalSearchParams<{ id: string; orcamento: string; item: string }>();
  const idVeiculo = lerId(params.id);
  const idOrcamento = lerId(params.orcamento);
  const idItem = lerId(params.item);
  const { voltar } = useVoltar();
  if (idVeiculo === null || idOrcamento === null || idItem === null) {
    return <Estado titulo="Editar item" mensagem="Item não encontrado." voltar={voltar} />;
  }
  return <TelaItem idVeiculo={idVeiculo} idOrcamento={idOrcamento} idItem={idItem} />;
}
