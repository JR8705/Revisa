import { ActivityIndicator, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';
import type { ReactNode } from 'react';
import type { TextInputProps } from 'react-native';

export function Campo({ rotulo, ...props }: TextInputProps & { rotulo: string }) {
  return (
    <View style={estilos.campo}>
      <Text style={estilos.rotulo}>{rotulo}</Text>
      <TextInput style={estilos.entrada} autoCapitalize="none" accessibilityLabel={rotulo} {...props} />
    </View>
  );
}

export function Botao({
  texto,
  aoTocar,
  ocupado = false,
}: {
  texto: string;
  aoTocar: () => void;
  ocupado?: boolean;
}) {
  return (
    <Pressable
      accessibilityRole="button"
      disabled={ocupado}
      onPress={aoTocar}
      style={({ pressed }) => [estilos.botao, (pressed || ocupado) && estilos.botaoApertado]}
    >
      {ocupado ? <ActivityIndicator color="#fff" /> : <Text style={estilos.textoBotao}>{texto}</Text>}
    </Pressable>
  );
}

export function Aviso({ texto }: { texto: string | null }) {
  return texto ? (
    <Text accessibilityRole="alert" style={estilos.aviso}>
      {texto}
    </Text>
  ) : null;
}

export function Carregando() {
  return (
    <View style={estilos.carregando}>
      <Text style={estilos.textoCarregando}>Carregando...</Text>
    </View>
  );
}

export function Tela({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <View style={estilos.tela}>
      <Text style={estilos.titulo}>{titulo}</Text>
      {children}
    </View>
  );
}

const estilos = StyleSheet.create({
  carregando: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  textoCarregando: { fontSize: 18, color: '#333' },
  tela: { flex: 1, padding: 24, gap: 16, justifyContent: 'center', maxWidth: 480, width: '100%', alignSelf: 'center' },
  titulo: { fontSize: 28, fontWeight: '700' },
  campo: { gap: 4 },
  rotulo: { fontSize: 14, color: '#333' },
  entrada: { borderWidth: 1, borderColor: '#999', borderRadius: 8, padding: 12, fontSize: 16 },
  botao: { backgroundColor: '#1f5fbf', borderRadius: 8, padding: 14, alignItems: 'center' },
  botaoApertado: { opacity: 0.7 },
  textoBotao: { color: '#fff', fontSize: 16, fontWeight: '600' },
  aviso: { color: '#b00020', fontSize: 14 },
});
