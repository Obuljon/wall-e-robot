type Props = {
  status: string;
};

export function StatusBadge({ status }: Props) {
  return (
    <span className={`badge badge--${status}`}>
      <span className="badge__dot" />
      {status}
    </span>
  );
}
