import { Link } from 'expo-router';
import { useRef, useState } from 'react';

import { Aviso, Botao, Campo, Tela } from '../componentes/Formulario';
import { useSessao } from '../sessao/contexto';
import { mensagemDeErro } from '../sessao/mensagem';

export default function Login() {
  const { entrar } = useSessao();
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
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
      await entrar(email.trim(), senha);
    } catch (erro) {
      setAviso(mensagemDeErro(erro));
    } finally {
      enviando.current = false;
      setOcupado(false);
    }
  }

  return (
    <Tela titulo="Revisa">
      <Campo
        rotulo="E-mail"
        value={email}
        onChangeText={setEmail}
        keyboardType="email-address"
        autoComplete="email"
        textContentType="username"
      />
      <Campo
        rotulo="Senha"
        value={senha}
        onChangeText={setSenha}
        secureTextEntry
        autoComplete="current-password"
        textContentType="password"
        onSubmitEditing={enviar}
      />
      <Aviso texto={aviso} />
      <Botao texto="Entrar" aoTocar={enviar} ocupado={ocupado} />
      <Link href="/cadastro">Criar conta</Link>
    </Tela>
  );
}
