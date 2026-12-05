import { Outlet } from "react-router-dom";
import NavBar from "./NavBar";

export default function AppShell() {
  return (<><NavBar /><main className="page"><Outlet /></main></>);
}