import { Campo, Escolha, Interruptor } from '../componentes/Formulario';
import { COMBUSTIVEIS } from './formulario';
import type { FormVeiculo } from './formulario';

export function CamposVeiculo({
  form,
  mudar,
  edicao = false,
}: {
  form: FormVeiculo;
  mudar: (parte: Partial<FormVeiculo>) => void;
  edicao?: boolean;
}) {
  return (
    <>
      <Campo rotulo="Marca" value={form.marca} onChangeText={(marca) => mudar({ marca })} autoCapitalize="words" />
      <Campo rotulo="Modelo" value={form.modelo} onChangeText={(modelo) => mudar({ modelo })} autoCapitalize="words" />
      <Campo rotulo="Motor (opcional)" value={form.motor} onChangeText={(motor) => mudar({ motor })} />
      <Escolha
        rotulo="Combustível"
        opcoes={COMBUSTIVEIS}
        valor={form.combustivel}
        aoEscolher={(combustivel) => mudar({ combustivel })}
      />
      <Campo
        rotulo="Cilindrada (opcional, ex.: 1.6)"
        value={form.cilindrada}
        onChangeText={(cilindrada) => mudar({ cilindrada })}
        keyboardType="decimal-pad"
      />
      <Interruptor rotulo="Turbo" valor={form.turbo} aoMudar={(turbo) => mudar({ turbo })} />
      <Campo
        rotulo={edicao ? 'Nova placa (em branco mantém a atual)' : 'Placa (opcional)'}
        value={form.placa}
        onChangeText={(placa) => mudar({ placa })}
        autoCapitalize="characters"
      />
      <Campo
        rotulo="Ano de fabricação"
        value={form.ano_fabricacao}
        onChangeText={(ano_fabricacao) => mudar({ ano_fabricacao })}
        keyboardType="number-pad"
      />
      <Campo
        rotulo="Ano do modelo"
        value={form.ano_modelo}
        onChangeText={(ano_modelo) => mudar({ ano_modelo })}
        keyboardType="number-pad"
      />
      <Campo
        rotulo="Quilometragem atual"
        value={form.km_atual}
        onChangeText={(km_atual) => mudar({ km_atual })}
        keyboardType="number-pad"
      />
    </>
  );
}
