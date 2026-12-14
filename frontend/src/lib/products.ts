import {
  ReceiptText, TestTubes, ClipboardList, PackageOpen, ListChecks, MapPinned, Boxes, AppWindow, BellRing, Building2, FileSearch, Activity, BarChart3, Bot, BrainCircuit, ChartNoAxesGantt, CircleCheckBig, Compass, Cpu, Database,
  FlaskConical, Globe, Globe2, Landmark, LayoutDashboard, LibraryBig, Network, PanelsTopLeft, Search,
  Shapes, ShieldCheck, MessagesSquare, Split, Workflow, Radar, GitMerge, HardDrive, Cable, Zap, Lock, ScanSearch,
  HeartPulse, Telescope, Route, BedDouble, Scale, Unplug, Tent, ArrowRightLeft, DoorOpen, Scissors, CalendarClock, Hospital, type LucideIcon,
} from "lucide-react";

export interface Product {
  id: "atlas" | "nucleo" | "ia" | "infra" | "defesa" | "saude";
  name: string;
  category: string;
  description: string;
  icon: LucideIcon;
  items: { path: string; name: string; icon: LucideIcon; aliases?: string[] }[];
}

export const products: Product[] = [
  { id: "atlas", name: "Atlas", category: "Inteligência territorial", icon: Compass,
    description: "Mapas, indicadores municipais e investigação de eventos.",
    items: [
      { path: "/atlas", name: "Visão nacional", icon: LayoutDashboard, aliases: ["/cases"] },
      { path: "/atlas/municipios", name: "Atlas municipal", icon: MapPinned },
      { path: "/geo", name: "Mapa de eventos", icon: Globe2 },
      { path: "/geo/3d", name: "Globo 3D", icon: Globe },
      { path: "/atlas/linha-do-tempo", name: "Linha do tempo", icon: ChartNoAxesGantt },
      { path: "/atlas/cadastros", name: "Empresas e ativos", icon: Building2 },
      { path: "/atlas/investigacao", name: "Investigação", icon: ScanSearch },
      { path: "/graph", name: "Grafo de relações", icon: Network, aliases: ["/entity"] },
      { path: "/scenarios", name: "Cenários", icon: FlaskConical },
      { path: "/search", name: "Busca universal", icon: Search },
    ] },
  { id: "nucleo", name: "Núcleo", category: "Dados e operações", icon: LibraryBig,
    description: "Fontes de dados, contratos, planos de ação e fluxos de aprovação.",
    items: [
      { path: "/nucleo", name: "Catálogo de dados", icon: Database, aliases: ["/data"] },
      { path: "/nucleo/lake", name: "Lake e transformações", icon: HardDrive },
      { path: "/nucleo/fontes", name: "Fontes conectadas", icon: Cable },
      { path: "/nucleo/explorador", name: "Explorador de objetos", icon: Telescope },
      { path: "/nucleo/processos", name: "Mineração de processos", icon: Route },
      { path: "/nucleo/resolucao", name: "Resolução de entidades", icon: GitMerge },
      { path: "/nucleo/tipos-de-acao", name: "Tipos de ação", icon: Zap },
      { path: "/nucleo/continuidade", name: "Ontologia de continuidade", icon: Network },
      { path: "/nucleo/operacoes", name: "Centro de operações", icon: Activity },
      { path: "/nucleo/acoes", name: "Plano de ação", icon: ListChecks },
      { path: "/solucoes", name: "Soluções setoriais", icon: Boxes },
      { path: "/nucleo/contratos", name: "Contratações públicas", icon: Landmark },
      { path: "/nucleo/precos", name: "Pesquisa de preços", icon: ReceiptText },
      { path: "/nucleo/monitores", name: "Monitores", icon: BellRing },
      { path: "/nucleo/aplicativos", name: "Aplicativos", icon: AppWindow },
      { path: "/nucleo/linhagem", name: "Linhagem de dados", icon: Split },
      { path: "/ontology", name: "Editor de ontologia", icon: Shapes },
      { path: "/workflows", name: "Fluxos de trabalho", icon: Workflow },
      { path: "/analytics", name: "Análise de séries", icon: BarChart3 },
      { path: "/dashboards", name: "Painéis", icon: PanelsTopLeft },
    ] },
  { id: "ia", name: "IA", category: "Inteligência artificial", icon: MessagesSquare,
    description: "Consulta a documentos, agentes que propõem ações para aprovação humana, registro e avaliação de cada execução.",
    items: [
      { path: "/ia", name: "Assistente de pesquisa", icon: BrainCircuit, aliases: ["/copilot"] },
      { path: "/ia/relatorios", name: "Avaliar relatórios", icon: ClipboardList },
      { path: "/ia/laboratorio", name: "Laboratório de IA", icon: TestTubes },
      { path: "/ia/documentos", name: "Leitor de PDF", icon: FileSearch },
      { path: "/agents", name: "Agentes", icon: Bot },
      { path: "/ia/governanca", name: "IA governada", icon: Scale },
      { path: "/ia/avaliacoes", name: "Avaliações", icon: CircleCheckBig },
    ] },
  { id: "infra", name: "Infra", category: "Infraestrutura", icon: Cpu,
    description: "Serviços, permissões, auditoria e instalações na borda que sincronizam com a central.",
    items: [
      { path: "/infra", name: "Monitoramento", icon: Activity },
      { path: "/governance", name: "Governança", icon: ShieldCheck },
      { path: "/infra/privacidade", name: "Privacidade e acesso", icon: Lock },
      { path: "/infra/borda", name: "Borda e sincronização", icon: Unplug },
    ] },
  { id: "defesa", name: "Defesa", category: "Prontidão e continuidade", icon: ShieldCheck,
    description: "Quadro operacional em tempo real, continuidade de serviços, exercícios de crise e passagem de turno.",
    items: [
      { path: "/defesa/cop", name: "Quadro operacional", icon: Radar },
      { path: "/defesa/posto", name: "Posto de comando na borda", icon: Tent },
      { path: "/defesa/prontidao", name: "Prontidão institucional", icon: Activity },
      { path: "/defesa/sala", name: "Sala de situação", icon: MapPinned },
      { path: "/defesa/turnos", name: "Planos e turnos", icon: ListChecks },
      { path: "/defesa", name: "Oficina humanitária", icon: PackageOpen },
      { path: "/defesa/rodadas", name: "Rodadas e revisões", icon: ClipboardList },
    ] },
  { id: "saude", name: "Saúde", category: "Operação hospitalar", icon: HeartPulse,
    description: "Capacidade e leitos em tempo real a partir do prontuário, altas, centro cirúrgico, escala de enfermagem e rede regional.",
    items: [
      { path: "/saude", name: "Central de capacidade", icon: Activity },
      { path: "/saude/leitos", name: "Mapa de leitos", icon: BedDouble },
      { path: "/saude/alocacao", name: "Alocação e regulação", icon: ArrowRightLeft },
      { path: "/saude/altas", name: "Altas", icon: DoorOpen },
      { path: "/saude/cirurgias", name: "Centro cirúrgico", icon: Scissors },
      { path: "/saude/escala", name: "Escala de enfermagem", icon: CalendarClock },
      { path: "/saude/integracao", name: "Integração e conciliação", icon: Cable },
      { path: "/saude/rede", name: "Rede de saúde", icon: Hospital },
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
