import { createBrowserRouter } from "react-router";

import { Layout } from "../layout";
import { BNSChat, Home } from "../features";

export const RouteConstants = {
  ROOT: '/',
  BNS_RAG: 'bns-rag-chatbot'
}

export const router = createBrowserRouter([
  {
    Component: Layout,
    children: [
      {
        index: true,
        path: RouteConstants.ROOT,
        Component: Home,
      },
      {
        path: RouteConstants.BNS_RAG,
        children: [
          {
            index: true,
            Component: BNSChat
          }
        ]
      }
    ]
  }
])

