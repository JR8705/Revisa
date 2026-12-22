import { useLocalSearchParams, useRouter } from 'expo-router';
import { useEffect, useState } from 'react';
import { Text } from 'react-native';

import type { VeiculoResposta } from '../../../api/tipos';
import { Aviso, Botao, Tela } from '../../../componentes/Formulario';
import { useVoltar } from '../../../dados/navegar';
import { lerId } from '../../../dados/pagina';
import { useEnvio } from '../../../dados/useEnvio';
import { cliente } from '../../../sessao/contexto';
import { mensagemDeErro } from '../../../sessao/mensagem';
import { CamposVeiculo } from '../../../veiculos/CamposVeiculo';
import { formDeVeiculo, lerVeiculo } from '../../../veiculos/formulario';
import type { FormVeiculo } from '../../../veiculos/formulario';

export default function Veiculo() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const idVeiculo = lerId(id);
  const { voltar, voltarSeAindaAqui } = useVoltar();
  const [form, setForm] = useState<FormVeiculo | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const [tentativa, setTentativa] = useState(0);
  const [confirmando, setConfirmando] = useState(false);
  const envio = useEnvio();
  const roteador = useRouter();

  useEffect(() => {
    if (idVeiculo === null) {
      return;
    }
    let ativo = true;
    cliente
      .pedir<VeiculoResposta>('GET', `/veiculos/${idVeiculo}`)
      .then((veiculo) => {
        if (ativo) {
          setForm(formDeVeiculo(veiculo));
        }
      })
      .catch((erro) => {
        if (ativo) {
          setErroCarga(mensagemDeErro(erro));
        }
      });
    return () => {
      ativo = false;
    };
  }, [idVeiculo, tentativa]);

  if (idVeiculo === null) {
    return (
      <Tela titulo="Veículo">
        <Text>Veículo não encontrado.</Text>
        <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
      </Tela>
    );
  }
  if (erroCarga !== null) {
    return (
      <Tela titulo="Veículo">
        <Text>{erroCarga}</Text>
        <Botao
          texto="Tentar de novo"
          aoTocar={() => {
            setErroCarga(null);
            setTentativa((n) => n + 1);
          }}
        />
        <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
      </Tela>
    );
  }
  if (form === null) {
    return (
      <Tela titulo="Veículo">
        <Text>Carregando...</Text>
        <Botao texto="Voltar" variante="secundario" aoTocar={voltar} />
      </Tela>
    );
  }

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerVeiculo(form as FormVeiculo);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      await cliente.pedir('PATCH', `/veiculos/${idVeiculo}`, leitura.dados);
      voltarSeAindaAqui();
    });
  }

  function apagar() {
    envio.enviar(async () => {
      await cliente.pedir('DELETE', `/veiculos/${idVeiculo}`);
      voltarSeAindaAqui();
    });
  }

  return (
    <Tela titulo="Editar veículo">
      <CamposVeiculo form={form} mudar={(parte) => setForm({ ...form, ...parte })} edicao />
      <Aviso texto={envio.aviso} />
      <Botao texto="Salvar" aoTocar={salvar} ocupado={envio.ocupado} />
      <Botao
        texto="Orçamentos"
        variante="secundario"
        aoTocar={() => roteador.push({ pathname: '/veiculos/[id]/orcamentos', params: { id: String(idVeiculo) } })}
        desativado={envio.ocupado}
      />
      {confirmando ? (
        <>
          <Text>Apagar este veículo? Não dá para desfazer.</Text>
          <Botao texto="Confirmar exclusão" variante="perigo" aoTocar={apagar} ocupado={envio.ocupado} />
          <Botao texto="Cancelar" variante="secundario" aoTocar={() => setConfirmando(false)} desativado={envio.ocupado} />
        </>
      ) : (
        <Botao texto="Apagar veículo" variante="perigo" aoTocar={() => setConfirmando(true)} desativado={envio.ocupado} />
      )}
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
