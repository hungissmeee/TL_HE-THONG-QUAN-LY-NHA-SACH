import { useEffect, useId, useState, type ReactNode } from "react";
import { Eye, EyeOff } from "lucide-react";
import "./password-field.css";

type Props = {
  label: ReactNode;
  value: string;
  onChange: (value: string) => void;
  autoComplete: "current-password" | "new-password";
  id?: string;
  className?: string;
  placeholder?: string;
  autoFocus?: boolean;
  minLength?: number;
};

export function PasswordField({label, value, onChange, id, className = "", ...input}: Props) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const [visible, setVisible] = useState(false);
  const action = visible ? "Ẩn mật khẩu" : "Hiện mật khẩu";
  const Icon = visible ? EyeOff : Eye;

  useEffect(() => { if (!value) setVisible(false); }, [value]);

  return <div className={"password-field " + className}>
    <label id={inputId + "-label"} htmlFor={inputId}>{label}</label>
    <div className="password-control">
      <input {...input} id={inputId} type={visible ? "text" : "password"} required maxLength={128}
        autoCapitalize="none" spellCheck={false} autoCorrect="off"
        value={value} onChange={event => onChange(event.target.value)}/>
      <button type="button" title={action} aria-controls={inputId} aria-describedby={inputId + "-label"}
        onMouseDown={event => event.preventDefault()} onClick={() => setVisible(show => !show)}>
        <Icon size={19} aria-hidden="true"/>
        <span>{action}</span>
      </button>
    </div>
  </div>;
}
