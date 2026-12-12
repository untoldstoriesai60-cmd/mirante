import {
  ReceiptText, TestTubes, ClipboardList, PackageOpen, ListChecks, MapPinned, Boxes, AppWindow, BellRing, Building2, FileSearch, Activity, BarChart3, Bot, BrainCircuit, ChartNoAxesGantt, CircleCheckBig, Compass, Cpu, Database,
  FlaskConical, Globe, Globe2, Landmark, LayoutDashboard, LibraryBig, Network, PanelsTopLeft, Search,
  Shapes, ShieldCheck, Sparkles, Split, Workflow, type LucideIcon,
} from "lucide-react";

export interface Product {
  id: "atlas" | "nucleo" | "ia" | "infra" | "defesa";
  name: string;
  category: string;
  description: string;
  icon: LucideIcon;
  items: { path: string; name: string; icon: LucideIcon; aliases?: string[] }[];
}

export const products: Product[] = [
  { id: "atlas", name: "Atlas", category: "Inteligência territorial", icon: Compass,
    description: "Explore mapas, acompanhe eventos e investigue casos pelo território brasileiro.",
    items: [
      { path: "/atlas", name: "Command Center", icon: LayoutDashboard, aliases: ["/cases"] },
      { path: "/atlas/municipios", name: "Atlas municipal", icon: MapPinned },
      { path: "/geo", name: "Geo Intelligence", icon: Globe2 },
      { path: "/geo/3d", name: "Globo 3D", icon: Globe },
      { path: "/atlas/linha-do-tempo", name: "Linha do tempo", icon: ChartNoAxesGantt },
      { path: "/atlas/cadastros", name: "Empresas e ativos", icon: Building2 },
      { path: "/graph", name: "Knowledge Graph", icon: Network, aliases: ["/entity"] },
      { path: "/scenarios", name: "Scenario Lab", icon: FlaskConical },
      { path: "/search", name: "Busca universal", icon: Search },
    ] },
  { id: "nucleo", name: "Núcleo", category: "Dados e operações", icon: LibraryBig,
    description: "Conecte fontes, rastreie indicadores e crie painéis e fluxos de aprovação.",
    items: [
      { path: "/nucleo", name: "Data Hub", icon: Database, aliases: ["/data"] },
      { path: "/nucleo/continuidade", name: "Ontologia de continuidade", icon: Network },
      { path: "/nucleo/operacoes", name: "Centro de operações", icon: Activity },
      { path: "/nucleo/acoes", name: "Plano de ação", icon: ListChecks },
      { path: "/solucoes", name: "Soluções setoriais", icon: Boxes },
      { path: "/nucleo/contratos", name: "Contratações públicas", icon: Landmark },
      { path: "/nucleo/precos", name: "Pesquisa de preços", icon: ReceiptText },
      { path: "/nucleo/monitores", name: "Monitores", icon: BellRing },
      { path: "/nucleo/aplicativos", name: "Aplicativos", icon: AppWindow },
      { path: "/nucleo/linhagem", name: "Linhagem de dados", icon: Split },
      { path: "/ontology", name: "Ontology Engine", icon: Shapes },
      { path: "/workflows", name: "Workflow Studio", icon: Workflow },
      { path: "/analytics", name: "Analytics", icon: BarChart3 },
      { path: "/dashboards", name: "Painéis", icon: PanelsTopLeft },
    ] },
  { id: "ia", name: "IA", category: "Inteligência artificial", icon: Sparkles,
    description: "Consulte evidências, configure agentes e avalie a busca do Copilot.",
    items: [
      { path: "/ia", name: "AI Copilot", icon: BrainCircuit, aliases: ["/copilot"] },
      { path: "/ia/relatorios", name: "Avaliar relatórios", icon: ClipboardList },
      { path: "/ia/laboratorio", name: "Laboratório de IA", icon: TestTubes },
      { path: "/ia/documentos", name: "Leitor de PDF", icon: FileSearch },
      { path: "/agents", name: "Agent Studio", icon: Bot },
      { path: "/ia/avaliacoes", name: "Avaliações", icon: CircleCheckBig },
    ] },
  { id: "infra", name: "Infra", category: "Infraestrutura", icon: Cpu,
    description: "Monitore os serviços e gerencie projetos, acessos e auditoria.",
    items: [
      { path: "/infra", name: "Monitoramento", icon: Activity },
      { path: "/governance", name: "Governance", icon: ShieldCheck },
    ] },
  { id: "defesa", name: "Defesa", category: "Prontidão e continuidade", icon: ShieldCheck,
    description: "Acompanhe serviços essenciais, coordene exercícios de crise e revise as evidências com outra equipe.",
    items: [
      { path: "/defesa/prontidao", name: "Prontidão institucional", icon: Activity },
      { path: "/defesa/sala", name: "Sala de situação", icon: MapPinned },
      { path: "/defesa/turnos", name: "Planos e turnos", icon: ListChecks },
      { path: "/defesa", name: "Oficina humanitária", icon: PackageOpen },
      { path: "/defesa/rodadas", name: "Rodadas e revisões", icon: ClipboardList },
    ] },
];

export function activeItem(product: Product, pathname: string) {
  const path = pathname.replace(/\/+$/, "").toLowerCase();
  return product.items.find((item) => item.path === path ||
    item.aliases?.some((alias) => path === alias || path.startsWith(alias + "/")));
}

export interface Overview {
  checked_at: string;
  version: string;
  worker: "online" | "disabled" | "stopped";
  queued: number;
  running: number;
  success_24h: number;
  errors_24h: number;
  events: number;
  indicators: number;
}
