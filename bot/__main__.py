"""Run FileToLink with: python3 -m bot"""
import asyncio

from .app import main

if __name__ == "__main__":
    asyncio.run(main())
