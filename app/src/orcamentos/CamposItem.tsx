import { useState } from 'react';
import { Text } from 'react-native';

import type { CategoriaResposta } from '../api/tipos';
import { Campo, Escolha } from '../componentes/Formulario';
import { TIPOS_ITEM } from './descrever';
import type { FormItem } from './formulario';

function semAcento(texto: string): string {
  return texto
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

export function CamposItem({
  form,
  mudar,
  categorias,
}: {
  form: FormItem;
  mudar: (parte: Partial<FormItem>) => void;
  categorias: CategoriaResposta[];
}) {
  const [busca, setBusca] = useState('');
  const termo = semAcento(busca.trim());
  const visiveis = categorias.filter(
    (categoria) => categoria.id === form.id_categoria || semAcento(categoria.nome).includes(termo),
  );
  return (
    <>
      <Escolha rotulo="Tipo" opcoes={TIPOS_ITEM} valor={form.tipo} aoEscolher={(tipo) => mudar({ tipo })} />
      <Campo rotulo="Buscar categoria" value={busca} onChangeText={setBusca} />
      {visiveis.length === 0 ? <Text>Nenhuma categoria com esse nome.</Text> : null}
      <Escolha
        rotulo="Categoria"
        opcoes={visiveis.map((categoria) => ({ valor: String(categoria.id), rotulo: categoria.nome }))}
        valor={form.id_categoria === null ? null : String(form.id_categoria)}
        aoEscolher={(id) => mudar({ id_categoria: Number(id) })}
      />
      <Campo
        rotulo="Descrição"
        value={form.descricao}
        onChangeText={(descricao) => mudar({ descricao })}
        autoCapitalize="sentences"
      />
      <Campo
        rotulo="Quantidade"
        value={form.quantidade}
        onChangeText={(quantidade) => mudar({ quantidade })}
        keyboardType="decimal-pad"
      />
      <Campo
        rotulo="Valor unitário (R$)"
        value={form.valor_unitario}
        onChangeText={(valor_unitario) => mudar({ valor_unitario })}
        keyboardType="decimal-pad"
      />
    </>
  );
}
