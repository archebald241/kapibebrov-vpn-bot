import type { ReactNode } from "react";
import type { AwgConfig } from "../api/types";

const STATE_TEXT: Record<AwgConfig["state"], string> = {
  online: "онлайн",
  offline: "офлайн",
  disabled: "отключён",
  limited: "отключён лимитом",
};

export function AwgConfigList({
  items,
  onOpen,
  onDelete,
  onEnable,
  onDisable,
  renderDetail,
}: {
  items: AwgConfig[];
  onOpen?: (item: AwgConfig) => void;
  onDelete?: (item: AwgConfig) => void;
  onEnable?: (item: AwgConfig) => void;
  onDisable?: (item: AwgConfig) => void;
  renderDetail?: (item: AwgConfig) => ReactNode;
}) {
  if (!items.length) return <p className="empty muted">Конфигов AmneziaWG пока нет.</p>;
  return (
    <div className="stack">
      {items.map((item) => (
        <article className="awg-item" key={item.id}>
          <div className="row">
            <strong>#{item.slot}{item.name ? ` · ${item.name}` : ""}</strong>
            <span className={item.state === "online" ? "ok" : item.state === "offline" ? "muted" : "bad"}>{STATE_TEXT[item.state]}</span>
          </div>
          <div className="muted">{item.address || "адрес неизвестен"}</div>
          <div className="actions">
            {onOpen && item.state !== "limited" ? <button className="ghost" type="button" onClick={() => onOpen(item)}>Файл и QR</button> : null}
            {onEnable && item.state !== "online" && item.state !== "offline" ? <button className="ghost" type="button" onClick={() => onEnable(item)}>Включить</button> : null}
            {onDisable && (item.state === "online" || item.state === "offline") ? <button className="ghost" type="button" onClick={() => onDisable(item)}>Выключить</button> : null}
            {onDelete ? <button className="danger" type="button" onClick={() => onDelete(item)}>Удалить</button> : null}
          </div>
          {renderDetail ? renderDetail(item) : null}
        </article>
      ))}
    </div>
  );
}
