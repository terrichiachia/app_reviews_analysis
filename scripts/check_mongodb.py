'''
MongoDB 檢查工具
用於檢查資料庫狀態、索引、驗證規則等
'''

import sys
sys.path.append('.')

from src.database.mongodb_client import MongoDBClient
from loguru import logger
from rich.console import Console
from rich.table import Table

console = Console()

def check_collection():
    '''檢查 MongoDB 集合的狀態'''
    console.rule("[bold blue]MongoDB Collection Check[/bold blue]")

    with MongoDBClient(auto_setup=False) as client:
        collections = client.db.list_collection_names()

        table = Table(title='Collections 列表')
        table.add_column('名稱', style='cyan')
        table.add_column('文檔數量', style='magenta')
        table.add_column('索引數量', style='green')

        for coll_name in collections:
            coll = client.db[coll_name]
            doc_count = coll.count_documents({})
            index_count = len(coll.index_information())

            table.add_row(coll_name, str(doc_count), str(index_count))

        console.print(table)

def check_indexes():
    """檢查索引"""
    console.print("\n[bold cyan]🔍 檢查索引...[/bold cyan]")
    
    with MongoDBClient(auto_setup=False) as client:
        collections = ["raw_reviews", "processed_reviews", "scraper_logs"]
        
        for coll_name in collections:
            console.print(f"\n[yellow]{coll_name}:[/yellow]")
            indexes = client.list_indexes(coll_name)

def check_validators():
    """檢查驗證規則"""
    console.print("\n[bold cyan]✅ 檢查驗證規則...[/bold cyan]")
    
    with MongoDBClient(auto_setup=False) as client:
        collections = ["raw_reviews", "processed_reviews"]
        
        for coll_name in collections:
            coll_info = client.db.command("listCollections", filter={"name": coll_name})
            
            if coll_info["cursor"]["firstBatch"]:
                info = coll_info["cursor"]["firstBatch"][0]
                if "options" in info and "validator" in info["options"]:
                    console.print(f"[green]✅ {coll_name} 有驗證規則[/green]")
                else:
                    console.print(f"[yellow]⚠️  {coll_name} 無驗證規則[/yellow]")

def main():
    '''主函數'''
    console.print('MongoDB 資料庫驗證工具')

    try:
        check_collection()
        check_indexes()
        check_validators()

        console.print('\n[bold green]所有檢查完成！[/bold green]')
    except Exception as e:
        console.print(f'[bold red]檢查失敗：{e}[/bold red]\n')

if __name__ == '__main__':
    main()