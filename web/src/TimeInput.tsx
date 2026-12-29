type Props = {
  value: string;
  onChange: (value: string) => void;
  label?: string;
  seconds?: boolean;
};

// Native time inputs can still show AM/PM even when the page language is Vietnamese.
export function TimeInput({ value, onChange, label, seconds = false }: Props) {
  const format = seconds ? "HH:mm:ss" : "HH:mm";
  const pattern = "(?:[01][0-9]|2[0-3]):[0-5][0-9]" + (seconds ? ":[0-5][0-9]" : "");
  return <input type="text" inputMode="numeric" autoComplete="off" required aria-label={label}
    className="time-input" placeholder={format} value={value} pattern={pattern}
    title={"Định dạng 24 giờ (" + format + ")"} maxLength={format.length}
    onInvalid={event => event.currentTarget.setCustomValidity(
      "Nhập giờ theo dạng " + format + (seconds ? " (00:00:00 – 23:59:59)." : " (00:00 – 23:59).")
    )}
    onChange={event => {
      const input = event.currentTarget;
      input.setCustomValidity("");
      let next = input.value;
      // Numeric phone keyboards have no colon. Insert separators as digits are entered.
      if (next.length > value.length || /^\d+$/.test(next)) {
        next = next.replace(/^(\d{2})(\d)/, "$1:$2");
        if (seconds) next = next.replace(/^(\d{2}:\d{2})(\d)/, "$1:$2");
      }
      onChange(next);
    }}/>;
}
