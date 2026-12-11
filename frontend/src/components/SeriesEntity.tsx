import { api } from "../lib/api";
import { useAsync } from "../lib/hooks";
import { ErrorBox } from "./ui";

interface Option { id: string; name: string }

export default function SeriesEntity({ indicators, entity, change }: {
  indicators: string[]; entity: string; change: (value: string) => void;
}) {
  const keys = indicators.join(",");
  const options = useAsync(() => keys ? api.get<Option[]>("/analytics/entities", { indicators: keys }) : Promise.resolve([]), [keys]);
  const list = options.data ?? [];
  const available = list.some((item) => item.id === entity);
  return <>
    <label>Entidade
      <select value={entity} onChange={(e) => change(e.target.value)} disabled={!keys}>
        {!available && <option value={entity}>{entity === "pais:BR" ? "Brasil" : entity}{list.length > 0 && " · sem dados"}</option>}
        {list.map((item) => <option key={item.id} value={item.id}>
          {item.name}{item.id !== item.name && " · " + item.id}
        </option>)}
      </select>
    </label>
    <ErrorBox error={options.error} />
  </>;
}
