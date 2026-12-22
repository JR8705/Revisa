import { useLocalSearchParams } from 'expo-router';
import { useCallback, useState } from 'react';

import type { OrcamentoDetalheResposta } from '../../../../../api/tipos';
import { Estado } from '../../../../../componentes/Estado';
import { Aviso, Botao, Tela } from '../../../../../componentes/Formulario';
import { useVoltar } from '../../../../../dados/navegar';
import { lerId } from '../../../../../dados/pagina';
import { useCarga } from '../../../../../dados/useCarga';
import { useEnvio } from '../../../../../dados/useEnvio';
import { CamposOrcamento } from '../../../../../orcamentos/CamposOrcamento';
import { caminhoDoOrcamento } from '../../../../../orcamentos/dados';
import { formDeOrcamento, lerOrcamento } from '../../../../../orcamentos/formulario';
import { cliente } from '../../../../../sessao/contexto';

export default function EditarOrcamento() {
  const params = useLocalSearchParams<{ id: string; orcamento: string }>();
  const idVeiculo = lerId(params.id);
  const idOrcamento = lerId(params.orcamento);
  const { voltar } = useVoltar();
  if (idVeiculo === null || idOrcamento === null) {
    return <Estado titulo="Editar orçamento" mensagem="Orçamento não encontrado." voltar={voltar} />;
  }
  return <Carga caminho={caminhoDoOrcamento(idVeiculo, idOrcamento)} />;
}

function Carga({ caminho }: { caminho: string }) {
  const { voltar } = useVoltar();
  const [orcamento, setOrcamento] = useState<OrcamentoDetalheResposta | null>(null);
  const buscar = useCallback(async () => {
    const atual = await cliente.pedir<OrcamentoDetalheResposta>('GET', caminho);
    setOrcamento((anterior) => anterior ?? atual);
    return atual;
  }, [caminho]);
  const carga = useCarga(buscar);

  if (orcamento === null) {
    return <Estado titulo="Editar orçamento" erro={carga.erro} tentar={carga.recarregar} voltar={voltar} />;
  }
  if (orcamento.status !== 'PENDENTE') {
    return (
      <Estado titulo="Editar orçamento" mensagem="Este orçamento já foi decidido e não muda mais." voltar={voltar} />
    );
  }
  return <Formulario caminho={caminho} orcamento={orcamento} />;
}

function Formulario({ caminho, orcamento }: { caminho: string; orcamento: OrcamentoDetalheResposta }) {
  const { voltar, voltarSeAindaAqui } = useVoltar();
  const [form, setForm] = useState(() => formDeOrcamento(orcamento));
  const envio = useEnvio();

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerOrcamento(form);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      const { id_oficina, ...resto } = leitura.dados;
      await cliente.pedir('PATCH', caminho, id_oficina === orcamento.id_oficina ? resto : { id_oficina, ...resto });
      voltarSeAindaAqui();
    });
  }

  return (
    <Tela titulo="Editar orçamento">
      <CamposOrcamento
        form={form}
        mudar={(parte) => setForm((atual) => ({ ...atual, ...parte }))}
        ocupado={envio.ocupado}
      />
      <Aviso texto={envio.aviso} />
      <Botao texto="Salvar" aoTocar={salvar} ocupado={envio.ocupado} />
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
