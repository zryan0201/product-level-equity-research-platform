import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { MarketProvider } from "./components/MarketFeed";
import "@fontsource-variable/manrope/index.css";
import "./index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <BrowserRouter>
      <MarketProvider><App /></MarketProvider>
    </BrowserRouter>
  </React.StrictMode>
);
