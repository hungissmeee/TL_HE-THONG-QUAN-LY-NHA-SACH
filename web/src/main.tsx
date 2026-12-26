import { watchPublicRelease } from "./publicReload";
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./styles.css";
import "./admin-header.css";
import "./quantity-input.css";

watchPublicRelease("admin");
ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);