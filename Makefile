.PHONY: help up up-dev up-all down restart logs clean backup status

help:  ## 顯示幫助訊息
	@echo "可用指令："
	@echo "  make up          - 啟動基本服務（僅 MongoDB）"
	@echo "  make up-dev      - 啟動開發模式（MongoDB + Mongo Express）"
	@echo "  make up-all      - 啟動完整服務（MongoDB + ES + Kibana）"
	@echo "  make down        - 停止所有服務"
	@echo "  make restart     - 重啟服務"
	@echo "  make logs        - 查看所有日誌"
	@echo "  make logs-mongo  - 查看 MongoDB 日誌"
	@echo "  make logs-es     - 查看 Elasticsearch 日誌"
	@echo "  make clean       - 清除所有資料（危險！）"
	@echo "  make backup      - 備份 MongoDB 資料"
	@echo "  make status      - 檢查服務狀態"

up:  ## 啟動基本服務
	@echo "🚀 啟動 MongoDB..."
	docker-compose up -d mongodb
	@echo "✅ MongoDB 已啟動！"
	@echo "連線資訊: mongodb://admin:password123@localhost:27017/"

up-dev:  ## 啟動開發模式
	@echo "🚀 啟動開發模式（MongoDB + Mongo Express）..."
	docker-compose --profile dev up -d
	@echo "✅ 服務已啟動！"
	@echo "MongoDB: mongodb://admin:password123@localhost:27017/"
	@echo "Mongo Express: http://localhost:8081"

up-all:  ## 啟動完整服務
	@echo "🚀 啟動完整服務（MongoDB + ES + Kibana）..."
	docker-compose --profile dev --profile with-es up -d
	@echo "✅ 所有服務已啟動！"
	@echo "MongoDB: mongodb://admin:password123@localhost:27017/"
	@echo "Mongo Express: http://localhost:8081"
	@echo "Elasticsearch: http://localhost:9200"
	@echo "Kibana: http://localhost:5601"

down:  ## 停止服務
	@echo "🛑 停止所有服務..."
	docker-compose down
	@echo "✅ 服務已停止"

restart:  ## 重啟服務
	@echo "🔄 重啟服務..."
	docker-compose restart
	@echo "✅ 服務已重啟"

logs:  ## 查看所有日誌
	docker-compose logs -f

logs-mongo:  ## 查看 MongoDB 日誌
	docker-compose logs -f mongodb

logs-es:  ## 查看 ES 日誌
	docker-compose logs -f elasticsearch

clean:  ## 清除所有資料
	@echo "⚠️  警告：這會刪除所有資料（包括 Docker volumes）！"
	@read -p "確定要繼續嗎？輸入 'yes' 確認: " confirm && [ "$$confirm" = "yes" ]
	docker-compose down -v
	@echo "✅ 所有資料已清除"

backup:  ## 備份 MongoDB
	@echo "💾 開始備份 MongoDB..."
	@mkdir -p backups
	docker exec securities-mongodb mongodump \
		--username admin \
		--password password123 \
		--authenticationDatabase admin \
		--out /data/backup
	docker cp securities-mongodb:/data/backup ./backups/backup_$(shell date +%Y%m%d_%H%M%S)
	@echo "✅ 備份完成！"

status:  ## 檢查服務狀態
	@echo "📊 服務狀態："
	@docker-compose ps
	@echo ""
	@echo "🏥 健康檢查："
	@echo -n "MongoDB: "
	@docker inspect --format='{{.State.Health.Status}}' securities-mongodb 2>/dev/null || echo "未啟動"
	@echo -n "Elasticsearch: "
	@docker inspect --format='{{.State.Health.Status}}' securities-elasticsearch 2>/dev/null || echo "未啟動"