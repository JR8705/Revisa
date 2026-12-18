import { useState } from 'react';

import { Aviso, Botao, Campo, Tela } from '../../componentes/Formulario';
import { useVoltar } from '../../dados/navegar';
import { useEnvio } from '../../dados/useEnvio';
import { lerOficina } from '../../oficinas/formulario';
import { cliente } from '../../sessao/contexto';

export default function NovaOficina() {
  const { voltar, voltarSeAindaAqui } = useVoltar();
  const [form, setForm] = useState({ nome: '', cidade: '', telefone: '' });
  const envio = useEnvio();

  function salvar() {
    envio.enviar(async () => {
      const leitura = lerOficina(form);
      if (leitura.erro !== undefined) {
        envio.setAviso(leitura.erro);
        return;
      }
      await cliente.pedir('POST', '/oficinas', leitura.dados);
      voltarSeAindaAqui();
    });
  }

  return (
    <Tela titulo="Nova oficina">
      <Campo rotulo="Nome" value={form.nome} onChangeText={(nome) => setForm({ ...form, nome })} autoCapitalize="words" />
      <Campo
        rotulo="Cidade (opcional)"
        value={form.cidade}
        onChangeText={(cidade) => setForm({ ...form, cidade })}
        autoCapitalize="words"
      />
      <Campo
        rotulo="Telefone (opcional)"
        value={form.telefone}
        onChangeText={(telefone) => setForm({ ...form, telefone })}
        keyboardType="phone-pad"
      />
      <Aviso texto={envio.aviso} />
      <Botao texto="Salvar" aoTocar={salvar} ocupado={envio.ocupado} />
      <Botao texto="Voltar" variante="secundario" aoTocar={voltar} desativado={envio.ocupado} />
    </Tela>
  );
}
