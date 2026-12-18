import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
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

type Variante = 'principal' | 'secundario' | 'perigo';

export function Botao({
  texto,
  aoTocar,
  ocupado = false,
  desativado = false,
  variante = 'principal',
}: {
  texto: string;
  aoTocar: () => void;
  ocupado?: boolean;
  desativado?: boolean;
  variante?: Variante;
}) {
  const secundario = variante === 'secundario';
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={texto}
      accessibilityState={{ disabled: ocupado || desativado }}
      disabled={ocupado || desativado}
      onPress={aoTocar}
      style={({ pressed }) => [
        estilos.botao,
        estilos[variante],
        (pressed || ocupado || desativado) && estilos.botaoApertado,
      ]}
    >
      {ocupado ? (
        <ActivityIndicator color={secundario ? '#1f5fbf' : '#fff'} />
      ) : (
        <Text style={[estilos.textoBotao, secundario && estilos.textoSecundario]}>{texto}</Text>
      )}
    </Pressable>
  );
}

export function Escolha<T extends string>({
  rotulo,
  opcoes,
  valor,
  aoEscolher,
}: {
  rotulo: string;
  opcoes: { valor: T; rotulo: string }[];
  valor: T | null;
  aoEscolher: (valor: T) => void;
}) {
  return (
    <View style={estilos.campo} accessibilityRole="radiogroup" accessibilityLabel={rotulo}>
      <Text style={estilos.rotulo}>{rotulo}</Text>
      <View style={estilos.opcoes}>
        {opcoes.map((opcao) => {
          const marcada = opcao.valor === valor;
          return (
            <Pressable
              key={opcao.valor}
              accessibilityRole="radio"
              accessibilityLabel={opcao.rotulo}
              accessibilityState={{ checked: marcada }}
              onPress={() => aoEscolher(opcao.valor)}
              style={[estilos.opcao, marcada && estilos.opcaoMarcada]}
            >
              <Text style={marcada ? estilos.textoOpcaoMarcada : undefined}>{opcao.rotulo}</Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

export function Interruptor({
  rotulo,
  valor,
  aoMudar,
}: {
  rotulo: string;
  valor: boolean;
  aoMudar: (valor: boolean) => void;
}) {
  return (
    <View style={estilos.interruptor}>
      <Text style={estilos.rotulo}>{rotulo}</Text>
      <Switch accessibilityLabel={rotulo} value={valor} onValueChange={aoMudar} />
    </View>
  );
}

export function Item({ titulo, detalhe, aoTocar }: { titulo: string; detalhe?: string; aoTocar?: () => void }) {
  return (
    <Pressable
      accessibilityRole={aoTocar ? 'button' : undefined}
      accessibilityLabel={titulo}
      disabled={!aoTocar}
      onPress={aoTocar}
      style={({ pressed }) => [estilos.item, pressed && estilos.botaoApertado]}
    >
      <Text style={estilos.tituloItem}>{titulo}</Text>
      {detalhe ? <Text style={estilos.detalheItem}>{detalhe}</Text> : null}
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
    <ScrollView contentContainerStyle={estilos.tela} keyboardShouldPersistTaps="handled">
      <Text style={estilos.titulo}>{titulo}</Text>
      {children}
    </ScrollView>
  );
}

export function Subtitulo({ texto }: { texto: string }) {
  return <Text style={estilos.subtitulo}>{texto}</Text>;
}

const estilos = StyleSheet.create({
  carregando: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  textoCarregando: { fontSize: 18, color: '#333' },
  tela: { flexGrow: 1, padding: 24, gap: 16, justifyContent: 'center', maxWidth: 480, width: '100%', alignSelf: 'center' },
  titulo: { fontSize: 28, fontWeight: '700' },
  subtitulo: { fontSize: 20, fontWeight: '600', marginTop: 8 },
  opcoes: { flexDirection: 'row', flexWrap: 'wrap', gap: 8 },
  opcao: { borderWidth: 1, borderColor: '#999', borderRadius: 16, paddingVertical: 6, paddingHorizontal: 12 },
  opcaoMarcada: { backgroundColor: '#1f5fbf', borderColor: '#1f5fbf' },
  textoOpcaoMarcada: { color: '#fff' },
  interruptor: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  item: { borderWidth: 1, borderColor: '#ddd', borderRadius: 8, padding: 12, gap: 2 },
  tituloItem: { fontSize: 16, fontWeight: '600' },
  detalheItem: { fontSize: 14, color: '#555' },
  principal: {},
  secundario: { backgroundColor: 'transparent', borderWidth: 1, borderColor: '#1f5fbf' },
  perigo: { backgroundColor: '#b00020' },
  textoSecundario: { color: '#1f5fbf' },
  campo: { gap: 4 },
  rotulo: { fontSize: 14, color: '#333' },
  entrada: { borderWidth: 1, borderColor: '#999', borderRadius: 8, padding: 12, fontSize: 16 },
  botao: { backgroundColor: '#1f5fbf', borderRadius: 8, padding: 14, alignItems: 'center' },
  botaoApertado: { opacity: 0.7 },
  textoBotao: { color: '#fff', fontSize: 16, fontWeight: '600' },
  aviso: { color: '#b00020', fontSize: 14 },
});
