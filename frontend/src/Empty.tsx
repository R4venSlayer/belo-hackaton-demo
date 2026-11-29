import { Icon, type IconName } from "./iconos";

/** Estado vacío compuesto: ilustración, título, una línea y una sola acción. */
export function Empty({
  icon,
  title,
  text,
  action,
  actionLabel,
}: {
  icon: IconName;
  title: string;
  text: string;
  action?: () => void;
  actionLabel?: string;
}) {
  return (
    <div className="empty">
      <Icon name={icon} size={28} />
      <strong>{title}</strong>
      <p>{text}</p>
      {action && actionLabel && (
        <button className="primary" onClick={action}>
          {actionLabel}
        </button>
      )}
    </div>
  );
}
