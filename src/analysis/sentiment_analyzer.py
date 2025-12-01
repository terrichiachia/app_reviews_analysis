"""
情感分析器
使用 jackietung/bert-base-chinese-finetuned-sentiment 進行中文情感分析
支援 GPU 加速並優化批次處理
"""

import os
import sys
from typing import Dict, Any, List, Optional, Tuple
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification
from loguru import logger

# 確保專案根在 sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class SentimentAnalyzer:
    """
    情感分析器
    使用 jackietung/bert-base-chinese-finetuned-sentiment 模型
    支援 GPU 加速
    """
    
    # 情感標籤映射
    LABEL_MAP = {
        0: "negative",  # 負面
        1: "positive",   # 正面
        2: "neutral"   # 中性
    }
    
    def __init__(
        self,
        model_name: str = "jackietung/bert-base-chinese-finetuned-sentiment",
        device: Optional[str] = None,
        batch_size: int = 64  # GPU 時可以增加批次大小
    ):
        """
        初始化情感分析器
        
        Args:
            model_name: Hugging Face 模型名稱
            device: 運算設備 (None: 自動選擇, 'cpu', 'cuda', 'cuda:0' 等)
            batch_size: 批次處理大小
        """
        logger.info(f"🔧 初始化 SentimentAnalyzer (model={model_name})")
        
        try:
            # 自動選擇設備
            if device is None:
                if torch.cuda.is_available():
                    self.device = "cuda"
                    gpu_name = torch.cuda.get_device_name(0)
                    gpu_memory = torch.cuda.get_device_properties(0).total_memory / 1024**3
                    logger.info(f"🎮 偵測到 GPU，自動使用 CUDA")
                    logger.info(f"🎮 GPU 資訊: {gpu_name} ({gpu_memory:.2f} GB)")
                else:
                    self.device = "cpu"
                    logger.info("💻 未偵測到 GPU，使用 CPU")
            else:
                self.device = device
            
            logger.info(f"使用設備: {self.device}")
            logger.info(f"📦 批次大小: {batch_size}")
            
            # 載入模型和 tokenizer
            logger.info("載入模型中...")
            self.tokenizer = AutoTokenizer.from_pretrained(model_name)
            self.model = AutoModelForSequenceClassification.from_pretrained(model_name)
            self.model.to(self.device)
            self.model.eval()
            
            self.batch_size = batch_size
            
            # 如果使用 GPU，顯示記憶體使用情況
            if self.device.startswith('cuda'):
                self._log_gpu_memory()
            
            logger.success("✅ 情感分析模型載入完成")
            
        except Exception as e:
            logger.error(f"❌ SentimentAnalyzer 初始化失敗: {e}")
            raise
    
    def analyze(self, text: str) -> Dict[str, Any]:
        """
        分析單一文字的情感
        
        Args:
            text: 輸入文字
            
        Returns:
            Dict: {
                'sentiment': str,
                'sentiment_score': float,
                'probabilities': dict
            }
        """
        if not text or not text.strip():
            return {
                'sentiment': 'neutral',
                'sentiment_score': 0.5,
                'probabilities': {'positive': 0.33, 'neutral': 0.34, 'negative': 0.33}
            }
        
        try:
            # Tokenize
            inputs = self.tokenizer(
                text,
                return_tensors="pt",
                truncation=True,
                max_length=512,
                padding=True
            ).to(self.device)
            
            # 預測
            with torch.no_grad():
                outputs = self.model(**inputs)
                logits = outputs.logits
                probs = torch.softmax(logits, dim=1)[0]
            
            # 取得預測結果
            predicted_class = torch.argmax(probs).item()
            sentiment = self.LABEL_MAP[predicted_class]
            sentiment_score = probs[predicted_class].item()
            
            # 所有類別的機率
            probabilities = {
                'negative': probs[0].item(),
                'positive': probs[1].item(),
                'neutral': probs[2].item()
            }
            
            return {
                'sentiment': sentiment,
                'sentiment_score': float(sentiment_score),
                'probabilities': probabilities
            }
            
        except Exception as e:
            logger.error(f"情感分析失敗: {e}")
            return {
                'sentiment': 'neutral',
                'sentiment_score': 0.5,
                'probabilities': {'positive': 0.33, 'neutral': 0.34, 'negative': 0.33}
            }
    
    def batch_analyze(
        self,
        texts: List[str],
        batch_size: Optional[int] = None,
        show_progress: bool = True
    ) -> List[Dict[str, Any]]:
        """
        批次分析文字情感（GPU 加速）
        
        Args:
            texts: 文字列表
            batch_size: 批次大小（None 使用預設值）
            show_progress: 是否顯示進度
            
        Returns:
            List[Dict]: 情感分析結果列表
        """
        if not texts:
            return []
        
        # 使用指定的批次大小或預設值
        batch_size = batch_size or self.batch_size
        
        results = []
        total_batches = (len(texts) + batch_size - 1) // batch_size
        
        try:
            # 如果使用 GPU，在處理前清理快取
            if self.device.startswith('cuda'):
                torch.cuda.empty_cache()
            
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                batch_num = i // batch_size + 1
                
                # 過濾空字串
                valid_texts = [t if t and t.strip() else " " for t in batch]
                
                # Tokenize
                inputs = self.tokenizer(
                    valid_texts,
                    return_tensors="pt",
                    truncation=True,
                    max_length=512,
                    padding=True
                ).to(self.device)
                
                # 預測
                with torch.no_grad():
                    outputs = self.model(**inputs)
                    logits = outputs.logits
                    probs = torch.softmax(logits, dim=1)
                
                # 處理每個結果
                for j, prob in enumerate(probs):
                    predicted_class = torch.argmax(prob).item()
                    sentiment = self.LABEL_MAP[predicted_class]
                    sentiment_score = prob[predicted_class].item()
                    
                    results.append({
                        'sentiment': sentiment,
                        'sentiment_score': float(sentiment_score),
                        'probabilities': {
                            'negative': prob[0].item(),
                            'positive': prob[1].item(),
                            'neutral': prob[2].item()
                        }
                    })
                
                # 顯示進度
                if show_progress:
                    if batch_num % 10 == 0 or batch_num == total_batches:
                        progress = (batch_num / total_batches) * 100
                        logger.info(
                            f"情感分析進度: {batch_num}/{total_batches} 批次 "
                            f"({progress:.1f}%) - 已處理 {len(results)}/{len(texts)} 筆"
                        )
                        
                        # 如果使用 GPU，顯示記憶體使用
                        if self.device.startswith('cuda') and batch_num % 50 == 0:
                            self._log_gpu_memory()
            
            logger.success(f"✅ 批次情感分析完成，共 {len(results)} 筆")
            
            # 清理 GPU 記憶體
            if self.device.startswith('cuda'):
                torch.cuda.empty_cache()
            
            return results
            
        except Exception as e:
            logger.error(f"批次情感分析失敗: {e}")
            # 嘗試清理 GPU 記憶體
            if self.device.startswith('cuda'):
                torch.cuda.empty_cache()
            return []
    
    def get_sentiment_label(self, score: float) -> str:
        """
        根據分數獲取情感標籤（備用方法）
        
        Args:
            score: 情感分數 (0-1)
            
        Returns:
            str: 'positive', 'negative', 'neutral'
        """
        if score >= 0.6:
            return "positive"
        elif score <= 0.4:
            return "negative"
        else:
            return "neutral"
    
    def _log_gpu_memory(self):
        """記錄 GPU 記憶體使用情況"""
        if self.device.startswith('cuda'):
            device_id = 0 if self.device == 'cuda' else int(self.device.split(':')[1])
            allocated = torch.cuda.memory_allocated(device_id) / 1024**3
            reserved = torch.cuda.memory_reserved(device_id) / 1024**3
            logger.info(
                f"🎮 GPU 記憶體: 已分配 {allocated:.2f} GB, "
                f"已保留 {reserved:.2f} GB"
            )
    
    def get_device_info(self) -> Dict[str, Any]:
        """
        獲取設備資訊
        
        Returns:
            Dict: 設備資訊
        """
        info = {
            'device': self.device,
            'device_type': 'GPU' if self.device.startswith('cuda') else 'CPU',
            'batch_size': self.batch_size
        }
        
        if self.device.startswith('cuda'):
            device_id = 0 if self.device == 'cuda' else int(self.device.split(':')[1])
            info['gpu_name'] = torch.cuda.get_device_name(device_id)
            info['gpu_memory_total'] = torch.cuda.get_device_properties(device_id).total_memory / 1024**3
            info['gpu_memory_allocated'] = torch.cuda.memory_allocated(device_id) / 1024**3
            info['gpu_memory_reserved'] = torch.cuda.memory_reserved(device_id) / 1024**3
        
        return info
    
    def clear_gpu_cache(self):
        """清理 GPU 快取"""
        if self.device.startswith('cuda'):
            torch.cuda.empty_cache()
            logger.info("🧹 已清理 GPU 快取")


# 測試
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("測試 SentimentAnalyzer (GPU)")
    logger.info("=" * 60)
    
    # 初始化（自動選擇 GPU）
    analyzer = SentimentAnalyzer(device=None)  # None = 自動選擇
    
    # 顯示設備資訊
    device_info = analyzer.get_device_info()
    logger.info(f"設備資訊: {device_info}")
    
    # 測試文字
    test_texts = [
        "這個APP超級好用！推薦大家使用",
        "介面設計還可以，但功能不夠完整",
        "爛透了，一直閃退，浪費我的時間",
        "普通吧，沒有什麼特別的"
    ] * 100  # 400 筆測試資料
    
    # 批次分析（測試 GPU 速度）
    logger.info(f"\n測試批次分析 ({len(test_texts)} 筆)...")
    import time
    start_time = time.time()
    
    batch_results = analyzer.batch_analyze(test_texts, show_progress=True)
    
    elapsed_time = time.time() - start_time
    logger.info(f"批次分析完成:")
    logger.info(f"  總筆數: {len(batch_results)}")
    logger.info(f"  耗時: {elapsed_time:.2f} 秒")
    logger.info(f"  速度: {len(test_texts)/elapsed_time:.1f} 筆/秒")
    
    # 顯示部分結果
    logger.info("\n前 4 筆結果:")
    for i in range(4):
        logger.info(f"  {i+1}. {batch_results[i]['sentiment']} ({batch_results[i]['sentiment_score']:.3f})")
    
    # 顯示最終 GPU 記憶體使用
    if analyzer.device.startswith('cuda'):
        analyzer._log_gpu_memory()
    
    # 清理快取
    analyzer.clear_gpu_cache()