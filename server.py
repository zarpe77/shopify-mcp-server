#!/usr/bin/env python3
"""
MCP Server with Shopify integration for Render deployment
"""

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional
import httpx
import os
from mcp.server import Server
from mcp.server.models import InitializationOptions
import mcp.server.stdio
import mcp.types as types

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("shopify-mcp")

class ShopifyMCPServer:
    def __init__(self):
        self.server = Server("shopify-mcp")
        self.shop_url = os.getenv("SHOPIFY_SHOP_URL")  # e.g., "floridanomad.myshopify.com"
        self.access_token = os.getenv("SHOPIFY_ACCESS_TOKEN")
        
        if not self.shop_url or not self.access_token:
            raise ValueError("SHOPIFY_SHOP_URL and SHOPIFY_ACCESS_TOKEN environment variables are required")
        
        self.base_url = f"https://{self.shop_url}/admin/api/2024-01"
        self.headers = {
            "X-Shopify-Access-Token": self.access_token,
            "Content-Type": "application/json"
        }
        
        self.setup_handlers()

    def setup_handlers(self):
        """Set up MCP protocol handlers"""
        
        @self.server.list_tools()
        async def handle_list_tools() -> List[types.Tool]:
            """List available Shopify tools"""
            return [
                types.Tool(
                    name="get_products",
                    description="Get products from Shopify store",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer", "description": "Number of products to retrieve (default: 10)"},
                            "product_type": {"type": "string", "description": "Filter by product type"},
                            "vendor": {"type": "string", "description": "Filter by vendor"},
                            "status": {"type": "string", "enum": ["active", "archived", "draft"], "description": "Product status"}
                        }
                    }
                ),
                types.Tool(
                    name="get_product",
                    description="Get a specific product by ID",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "product_id": {"type": "string", "description": "The product ID", "required": True}
                        },
                        "required": ["product_id"]
                    }
                ),
                types.Tool(
                    name="search_products",
                    description="Search products by title or description",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query", "required": True},
                            "limit": {"type": "integer", "description": "Number of results (default: 10)"}
                        },
                        "required": ["query"]
                    }
                ),
                types.Tool(
                    name="get_orders",
                    description="Get recent orders from Shopify store",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer", "description": "Number of orders to retrieve (default: 10)"},
                            "status": {"type": "string", "enum": ["open", "closed", "cancelled"], "description": "Order status"},
                            "financial_status": {"type": "string", "description": "Financial status filter"}
                        }
                    }
                ),
                types.Tool(
                    name="get_customers",
                    description="Get customers from Shopify store",
                    inputSchema={
                        "type": "object",
                        "properties": {
                            "limit": {"type": "integer", "description": "Number of customers to retrieve (default: 10)"},
                            "email": {"type": "string", "description": "Filter by email address"}
                        }
                    }
                )
            ]

        @self.server.call_tool()
        async def handle_call_tool(name: str, arguments: Dict[str, Any]) -> List[types.TextContent]:
            """Handle tool calls"""
            try:
                if name == "get_products":
                    result = await self._get_products(**arguments)
                elif name == "get_product":
                    result = await self._get_product(**arguments)
                elif name == "search_products":
                    result = await self._search_products(**arguments)
                elif name == "get_orders":
                    result = await self._get_orders(**arguments)
                elif name == "get_customers":
                    result = await self._get_customers(**arguments)
                else:
                    raise ValueError(f"Unknown tool: {name}")
                
                return [types.TextContent(type="text", text=json.dumps(result, indent=2))]
                
            except Exception as e:
                logger.error(f"Error in tool {name}: {e}")
                return [types.TextContent(type="text", text=f"Error: {str(e)}")]

    async def _make_request(self, endpoint: str, params: Dict[str, Any] = None) -> Dict[str, Any]:
        """Make HTTP request to Shopify API"""
        url = f"{self.base_url}/{endpoint}"
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, headers=self.headers, params=params)
            response.raise_for_status()
            return response.json()

    async def _get_products(self, limit: int = 10, product_type: str = None, vendor: str = None, status: str = None) -> Dict[str, Any]:
        """Get products from Shopify"""
        params = {"limit": limit}
        if product_type:
            params["product_type"] = product_type
        if vendor:
            params["vendor"] = vendor
        if status:
            params["status"] = status
        
        return await self._make_request("products.json", params)

    async def _get_product(self, product_id: str) -> Dict[str, Any]:
        """Get specific product by ID"""
        return await self._make_request(f"products/{product_id}.json")

    async def _search_products(self, query: str, limit: int = 10) -> Dict[str, Any]:
        """Search products"""
        params = {"limit": limit, "title": query}
        return await self._make_request("products.json", params)

    async def _get_orders(self, limit: int = 10, status: str = None, financial_status: str = None) -> Dict[str, Any]:
        """Get orders from Shopify"""
        params = {"limit": limit}
        if status:
            params["status"] = status
        if financial_status:
            params["financial_status"] = financial_status
        
        return await self._make_request("orders.json", params)

    async def _get_customers(self, limit: int = 10, email: str = None) -> Dict[str, Any]:
        """Get customers from Shopify"""
        params = {"limit": limit}
        if email:
            params["email"] = email
        
        return await self._make_request("customers.json", params)

async def main():
    """Main server function"""
    try:
        # Create server instance
        shopify_server = ShopifyMCPServer()
        
        # Run the server
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await shopify_server.server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="shopify-mcp",
                    server_version="1.0.0",
                    capabilities=shopify_server.server.get_capabilities(
                        notification_options=None,
                        experimental_capabilities=None,
                    ),
                ),
            )
    except Exception as e:
        logger.error(f"Server error: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())
