import { Link } from 'expo-router';
import { useRef, useState } from 'react';

import { Aviso, Botao, Campo, Tela } from '../componentes/Formulario';
import { useSessao } from '../sessao/contexto';
import { mensagemDeErro } from '../sessao/mensagem';

export default function Cadastro() {
  const { cadastrar } = useSessao();
  const [nome, setNome] = useState('');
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
      await cadastrar({ nome: nome.trim(), email: email.trim(), senha });
    } catch (erro) {
      setAviso(mensagemDeErro(erro));
    } finally {
      enviando.current = false;
      setOcupado(false);
    }
  }

  return (
    <Tela titulo="Criar conta">
      <Campo rotulo="Nome" value={nome} onChangeText={setNome} autoCapitalize="words" autoComplete="name" />
      <Campo
        rotulo="E-mail"
        value={email}
        onChangeText={setEmail}
        keyboardType="email-address"
        autoComplete="email"
        textContentType="username"
      />
      <Campo
        rotulo="Senha (mínimo de 8 caracteres)"
        value={senha}
        onChangeText={setSenha}
        secureTextEntry
        autoComplete="new-password"
        textContentType="newPassword"
        onSubmitEditing={enviar}
      />
      <Aviso texto={aviso} />
      <Botao texto="Criar conta" aoTocar={enviar} ocupado={ocupado} />
      <Link href="/login">Já tenho conta</Link>
    </Tela>
  );
}
