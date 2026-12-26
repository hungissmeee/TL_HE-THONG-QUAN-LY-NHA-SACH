import { watchPublicRelease } from "./publicReload";
import React from "react";
import ReactDOM from "react-dom/client";
import StorefrontApp from "./StorefrontApp";
import "./storefront.css";
import "./quantity-input.css";

watchPublicRelease("shop");
ReactDOM.createRoot(document.getElementById("root")!).render(<React.StrictMode><StorefrontApp /></React.StrictMode>);
