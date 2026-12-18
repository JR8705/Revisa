import type { OficinaCriar } from '../api/tipos';
import { LIMITES, PADRAO_TELEFONE } from '../dados/limites';
import type { Leitura } from '../veiculos/formulario';

export type FormOficina = {
  nome: string;
  cidade: string;
  telefone: string;
};

export function lerOficina(form: FormOficina): Leitura<OficinaCriar> {
  const nome = form.nome.trim();
  const cidade = form.cidade.trim();
  const telefone = form.telefone.trim();
  if (nome.length < 2 || nome.length > LIMITES.nomeOficina) {
    return { erro: `Informe o nome da oficina (de 2 a ${LIMITES.nomeOficina} caracteres).` };
  }
  if (cidade !== '' && (cidade.length < 2 || cidade.length > LIMITES.cidade)) {
    return { erro: `A cidade precisa ter de 2 a ${LIMITES.cidade} caracteres.` };
  }
  if (
    telefone !== '' &&
    (telefone.length < LIMITES.telefoneMinimo || telefone.length > LIMITES.telefone || !PADRAO_TELEFONE.test(telefone))
  ) {
    return {
      erro: `Telefone com ${LIMITES.telefoneMinimo} a ${LIMITES.telefone} caracteres, só números, espaço, parênteses, + e -.`,
    };
  }
  return { dados: { nome, cidade: cidade || null, telefone: telefone || null } };
}
