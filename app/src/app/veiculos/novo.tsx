import { useState } from 'react';

import { Aviso, Botao, Tela } from '../../componentes/Formulario';
import { useVoltar } from '../../dados/navegar';
import { useEnvio } from '../../dados/useEnvio';
import { cliente } from '../../sessao/contexto';
import { CamposVeiculo } from '../../veiculos/CamposVeiculo';
import { formDeVeiculo, lerVeiculo } from '../../veiculos/formulario';

export default function NovoVeiculo() {
  const { voltar, voltarSeAindaAqui } = useVoltar();
  const [form, setForm] = useState(formDeVeiculo);
  const envio = useEnvio();

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerVeiculo(form);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      await cliente.pedir('POST', '/veiculos', leitura.dados);
      voltarSeAindaAqui();
    });
  }

  return (
    <Tela titulo="Novo veículo">
      <CamposVeiculo form={form} mudar={(parte) => setForm((atual) => ({ ...atual, ...parte }))} />
      <Aviso texto={envio.aviso} />
      <Botao texto="Salvar" aoTocar={salvar} ocupado={envio.ocupado} />
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
