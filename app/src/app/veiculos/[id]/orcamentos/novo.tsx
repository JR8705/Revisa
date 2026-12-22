import { useLocalSearchParams, useNavigation, useRouter } from 'expo-router';
import { useState } from 'react';

import type { OrcamentoResposta } from '../../../../api/tipos';
import { Estado } from '../../../../componentes/Estado';
import { Aviso, Botao, Tela } from '../../../../componentes/Formulario';
import { useVoltar } from '../../../../dados/navegar';
import { lerId } from '../../../../dados/pagina';
import { useEnvio } from '../../../../dados/useEnvio';
import { CamposOrcamento } from '../../../../orcamentos/CamposOrcamento';
import { caminhoDosOrcamentos } from '../../../../orcamentos/dados';
import { formDeOrcamento, lerOrcamento } from '../../../../orcamentos/formulario';
import { cliente } from '../../../../sessao/contexto';

export default function NovoOrcamento() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const idVeiculo = lerId(id);
  const roteador = useRouter();
  const navegacao = useNavigation();
  const { voltar } = useVoltar();
  const [form, setForm] = useState(() => formDeOrcamento());
  const envio = useEnvio();

  if (idVeiculo === null) {
    return <Estado titulo="Novo orçamento" mensagem="Veículo não encontrado." voltar={voltar} />;
  }

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerOrcamento(form);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      const novo = await cliente.pedir<OrcamentoResposta>(
        'POST',
        caminhoDosOrcamentos(idVeiculo as number),
        leitura.dados,
      );
      if (navegacao.isFocused()) {
        roteador.replace({
          pathname: '/veiculos/[id]/orcamentos/[orcamento]',
          params: { id: String(idVeiculo), orcamento: String(novo.id) },
        });
      }
    });
  }

  return (
    <Tela titulo="Novo orçamento">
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
