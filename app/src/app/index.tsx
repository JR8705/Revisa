import { useRef, useState } from 'react';
import { Text } from 'react-native';

import { Aviso, Botao, Tela } from '../componentes/Formulario';
import { useSessao } from '../sessao/contexto';
import { mensagemDeErro } from '../sessao/mensagem';

export default function Inicio() {
  const { usuario, sair } = useSessao();
  const [aviso, setAviso] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const enviando = useRef(false);

  async function enviar() {
    if (enviando.current) {
      return;
    }
    enviando.current = true;
    setAviso(null);
    setOcupado(true);
    try {
      await sair();
    } catch (erro) {
      setAviso(mensagemDeErro(erro));
      setOcupado(false);
    } finally {
      enviando.current = false;
    }
  }

  return (
    <Tela titulo={`Olá, ${usuario?.nome ?? ''}`}>
      <Text>{usuario?.email}</Text>
      <Aviso texto={aviso} />
      <Botao texto="Sair" aoTocar={enviar} ocupado={ocupado} />
    </Tela>
  );
}
