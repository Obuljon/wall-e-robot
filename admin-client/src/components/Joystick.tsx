type Props = {
  onForward: () => void;
  onBackward: () => void;
  onLeft: () => void;
  onRight: () => void;
  onStop: () => void;
};

export function Joystick({
  onForward,
  onBackward,
  onLeft,
  onRight,
  onStop,
}: Props) {
  return (
    <div className="joystick">
      <button className="ghost-button joystick__north" type="button" onClick={onForward}>
        Forward
      </button>
      <button className="ghost-button joystick__west" type="button" onClick={onLeft}>
        Left
      </button>
      <button className="primary-button joystick__center" type="button" onClick={onStop}>
        Stop
      </button>
      <button className="ghost-button joystick__east" type="button" onClick={onRight}>
        Right
      </button>
      <button className="ghost-button joystick__south" type="button" onClick={onBackward}>
        Reverse
      </button>
    </div>
  );
}
