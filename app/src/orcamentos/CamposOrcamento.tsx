import { useRouter } from 'expo-router';
import { Text } from 'react-native';

import { Botao, Campo, Escolha } from '../componentes/Formulario';
import { useCarga } from '../dados/useCarga';
import { carregarOficinas } from './dados';
import type { FormOrcamento } from './formulario';

export function CamposOrcamento({
  form,
  mudar,
  ocupado,
}: {
  form: FormOrcamento;
  mudar: (parte: Partial<FormOrcamento>) => void;
  ocupado: boolean;
}) {
  const roteador = useRouter();
  const oficinas = useCarga(carregarOficinas);
  return (
    <>
      {oficinas.erro !== null ? (
        <>
          <Text>{oficinas.erro}</Text>
          <Botao texto="Tentar de novo" variante="secundario" aoTocar={oficinas.recarregar} />
        </>
      ) : oficinas.dados === null ? (
        <Text>Carregando oficinas...</Text>
      ) : (
        <>
          {oficinas.dados.length === 0 ? (
            <Text>Cadastre uma oficina para lançar o orçamento.</Text>
          ) : (
            <Escolha
              rotulo="Oficina"
              opcoes={oficinas.dados.map((oficina) => ({ valor: String(oficina.id), rotulo: oficina.nome }))}
              valor={form.id_oficina === null ? null : String(form.id_oficina)}
              aoEscolher={(id) => mudar({ id_oficina: Number(id) })}
            />
          )}
          <Botao
            texto="Nova oficina"
            variante="secundario"
            aoTocar={() => roteador.push('/oficinas/nova')}
            desativado={ocupado}
          />
        </>
      )}
      <Campo
        rotulo="Data do orçamento (dia/mês/ano)"
        value={form.data}
        onChangeText={(data) => mudar({ data })}
        keyboardType="numbers-and-punctuation"
      />
      <Campo rotulo="Quilometragem do carro" value={form.km} onChangeText={(km) => mudar({ km })} keyboardType="number-pad" />
    </>
  );
}
