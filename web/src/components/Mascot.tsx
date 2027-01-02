interface Props {
  size: number;
  /** busy: the eyes look left and right. alive: breathes and blinks, for greetings. */
  state?: "idle" | "busy" | "alive";
}

export function Mascot({ size, state = "idle" }: Props) {
  return (
    <svg
      className="mascot"
      data-state={state}
      width={size}
      height={size}
      viewBox="0 0 100 100"
      aria-hidden="true"
    >
      <g fill="#7B5CFF">
        <circle cx="50" cy="27" r="23" />
        <circle cx="73" cy="50" r="23" />
        <circle cx="50" cy="73" r="23" />
        <circle cx="27" cy="50" r="23" />
        <circle cx="50" cy="50" r="28" />
      </g>
      <g className="mascot-eyes">
        <ellipse cx="40" cy="49" rx="8" ry="10" fill="#FFFFFF" />
        <ellipse cx="62" cy="49" rx="8" ry="10" fill="#FFFFFF" />
        <g className="mascot-pupils">
          <ellipse cx="43" cy="50" rx="3.6" ry="5.4" fill="#170B3B" />
          <ellipse cx="65" cy="50" rx="3.6" ry="5.4" fill="#170B3B" />
        </g>
      </g>
    </svg>
  );
}
