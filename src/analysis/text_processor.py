"""
文字處理工具
使用 ckip-transformers 進行中文分詞和詞性標註
支援 GPU 加速
"""

import os
import sys
from typing import List, Dict, Any, Optional, Tuple
import torch
from ckip_transformers.nlp import CkipWordSegmenter, CkipPosTagger
from loguru import logger
import time

# 確保專案根在 sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


class TextProcessor:
    """
    文字處理器
    使用 ckip-transformers 進行中文 NLP 處理
    支援 GPU 加速
    """
    
    def __init__(
        self,
        model_name: str = "bert-base",
        device: Optional[int] = None,  # None: 自動選擇, -1: CPU, 0+: GPU
        load_pos_tagger: bool = True,
        batch_size: int = 256  # GPU 時可以增加批次大小
    ):
        """
        初始化文字處理器
        
        Args:
            model_name: CKIP 模型名稱 ('bert-base' 或 'albert-base')
            device: 運算設備 (None: 自動選擇, -1: CPU, 0+: GPU 編號)
            load_pos_tagger: 是否載入詞性標註器
            batch_size: 批次處理大小
        """
        # 自動選擇設備
        if device is None:
            if torch.cuda.is_available():
                device = 0  # 使用第一張 GPU
                logger.info(f"偵測到 GPU，自動使用 CUDA 設備 {device}")
            else:
                device = -1  # 使用 CPU
                logger.info("未偵測到 GPU，使用 CPU")
        
        self.device = device
        self.batch_size = batch_size
        
        # 顯示設備資訊
        if self.device >= 0:
            gpu_name = torch.cuda.get_device_name(self.device)
            gpu_memory = torch.cuda.get_device_properties(self.device).total_memory / 1024**3
            logger.info(f"GPU 資訊: {gpu_name} ({gpu_memory:.2f} GB)")
            logger.info(f"批次大小: {batch_size}")
        
        logger.info(f"🔧 初始化 TextProcessor (model={model_name}, device={device})")
        
        try:
            # 載入斷詞器
            self.ws = CkipWordSegmenter(model=model_name, device=device)
            logger.success("斷詞器載入完成")
            
            # 載入詞性標註器（可選）
            self.pos = None
            if load_pos_tagger:
                self.pos = CkipPosTagger(model=model_name, device=device)
                logger.success("詞性標註器載入完成")
            
            # 停用詞
            self.stopwords = self._load_stopwords()
            logger.info(f"📝 載入 {len(self.stopwords)} 個停用詞")
            
            # 如果使用 GPU，顯示記憶體使用情況
            if self.device >= 0:
                self._log_gpu_memory()
            
        except Exception as e:
            logger.error(f"TextProcessor 初始化失敗: {e}")
            raise
    
    def tokenize(
        self,
        text: str,
        remove_stopwords: bool = True,
        use_pos: bool = False,
        keep_pos: Optional[List[str]] = None
    ) -> List[str]:
        """
        分詞
        
        Args:
            text: 輸入文字
            remove_stopwords: 是否移除停用詞
            use_pos: 是否使用詞性標註進行過濾
            keep_pos: 要保留的詞性列表（例如：['Na', 'Nb', 'Nc', 'VA', 'VB']）
            
        Returns:
            List[str]: 分詞結果
        """
        if not text or not text.strip():
            return []
        
        try:
            # 斷詞
            ws_results = self.ws([text])
            tokens = ws_results[0] if ws_results else []
            
            # 詞性標註過濾
            if use_pos and self.pos and keep_pos:
                pos_results = self.pos([text])
                if pos_results:
                    pos_tags = pos_results[0]
                    tokens = [
                        token for token, pos in zip(tokens, pos_tags)
                        if pos in keep_pos
                    ]
            
            # 移除停用詞
            if remove_stopwords:
                tokens = [
                    token for token in tokens
                    if token not in self.stopwords and len(token.strip()) > 0
                ]
            
            return tokens
            
        except Exception as e:
            logger.error(f"分詞失敗: {e}")
            return []
    
    def batch_tokenize(
        self,
        texts: List[str],
        remove_stopwords: bool = True,
        batch_size: Optional[int] = None,
        show_progress: bool = True
    ) -> List[List[str]]:
        """
        批次分詞（GPU 加速）
        
        Args:
            texts: 文字列表
            remove_stopwords: 是否移除停用詞
            batch_size: 批次大小（None 使用預設值）
            show_progress: 是否顯示進度
            
        Returns:
            List[List[str]]: 分詞結果列表
        """
        if not texts:
            return []
        
        # 使用指定的批次大小或預設值
        batch_size = batch_size or self.batch_size
        
        all_results = []
        total_batches = (len(texts) + batch_size - 1) // batch_size
        
        try:
            # 如果使用 GPU，在處理前清理快取
            if self.device >= 0:
                torch.cuda.empty_cache()
            
            # 分批處理
            for i in range(0, len(texts), batch_size):
                batch = texts[i:i + batch_size]
                batch_num = i // batch_size + 1
                
                # 過濾空字串
                valid_texts = [t if t and t.strip() else " " for t in batch]
                
                # 批次斷詞
                ws_results = self.ws(valid_texts)
                
                # 處理每個結果
                for tokens in ws_results:
                    if remove_stopwords:
                        tokens = [
                            token for token in tokens
                            if token not in self.stopwords and len(token.strip()) > 0
                        ]
                    all_results.append(tokens)
                
                # 顯示進度
                if show_progress:
                    if batch_num % 10 == 0 or batch_num == total_batches:
                        progress = (batch_num / total_batches) * 100
                        logger.info(
                            f"分詞進度: {batch_num}/{total_batches} 批次 "
                            f"({progress:.1f}%) - 已處理 {len(all_results)}/{len(texts)} 筆"
                        )
                        
                        # 如果使用 GPU，顯示記憶體使用
                        if self.device >= 0 and batch_num % 50 == 0:
                            self._log_gpu_memory()
            
            logger.success(f"批次分詞完成，共 {len(all_results)} 筆")
            
            # 清理 GPU 記憶體
            if self.device >= 0:
                torch.cuda.empty_cache()
            
            return all_results
            
        except Exception as e:
            logger.error(f"批次分詞失敗: {e}")
            # 嘗試清理 GPU 記憶體
            if self.device >= 0:
                torch.cuda.empty_cache()
            return []
    
    def get_pos_tags(self, text: str) -> List[Tuple[str, str]]:
        """
        獲取詞性標註
        
        Args:
            text: 輸入文字
            
        Returns:
            List[Tuple[str, str]]: (詞, 詞性) 的列表
        """
        if not self.pos:
            logger.warning("詞性標註器未載入")
            return []
        
        if not text or not text.strip():
            return []
        
        try:
            ws_results = self.ws([text])
            pos_results = self.pos([text])
            
            if ws_results and pos_results:
                return list(zip(ws_results[0], pos_results[0]))
            return []
            
        except Exception as e:
            logger.error(f"詞性標註失敗: {e}")
            return []
    
    def _load_stopwords(self) -> set:
        """載入停用詞"""
        # 基本中文停用詞
        basic_stopwords = {
            '的', '了', '在', '是', '我', '有', '和', '就', '不', '人',
            '都', '一', '一個', '上', '也', '很', '到', '說', '要', '去',
            '你', '會', '著', '沒有', '看', '好', '自己', '這', '個', '們',
            '但', '與', '或', '等', '被', '最', '該', '些', '您', '她',
            '他', '它', '啊', '呀', '吧', '呢', '嗎', '哦', '喔', '唷',
            '啦', '囉', '咧', '欸', '齁', '嘛', '喲', '哩', '咯', '嘞',
            '可以', '已經', '如果', '因為', '所以', '但是', '然後', '還是',
            '這個', '那個', '什麼', '怎麼', '為什麼', '的話', '之後', '以後'
        }
        
        # 從檔案載入更完整的停用詞表
        stopwords_file = os.path.join(ROOT, "config", "stopwords.txt")
        if os.path.exists(stopwords_file):
            try:
                with open(stopwords_file, 'r', encoding='utf-8') as f:
                    file_stopwords = {line.strip() for line in f if line.strip()}
                basic_stopwords.update(file_stopwords)
                logger.info(f"從檔案載入停用詞: {stopwords_file}")
            except Exception as e:
                logger.warning(f"無法載入停用詞檔案: {e}")
        
        return basic_stopwords
    
    def _log_gpu_memory(self):
        """記錄 GPU 記憶體使用情況"""
        if self.device >= 0:
            allocated = torch.cuda.memory_allocated(self.device) / 1024**3
            reserved = torch.cuda.memory_reserved(self.device) / 1024**3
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
            'device_type': 'GPU' if self.device >= 0 else 'CPU',
            'batch_size': self.batch_size
        }
        
        if self.device >= 0:
            info['gpu_name'] = torch.cuda.get_device_name(self.device)
            info['gpu_memory_total'] = torch.cuda.get_device_properties(self.device).total_memory / 1024**3
            info['gpu_memory_allocated'] = torch.cuda.memory_allocated(self.device) / 1024**3
            info['gpu_memory_reserved'] = torch.cuda.memory_reserved(self.device) / 1024**3
        
        return info
    
    def clear_gpu_cache(self):
        """清理 GPU 快取"""
        if self.device >= 0:
            torch.cuda.empty_cache()
            logger.info("🧹 已清理 GPU 快取")


# 測試
if __name__ == "__main__":
    logger.info("=" * 60)
    logger.info("測試 TextProcessor (GPU)")
    logger.info("=" * 60)
    
    # 初始化（自動選擇 GPU）
    processor = TextProcessor(device=None)  # None = 自動選擇
    
    # 顯示設備資訊
    device_info = processor.get_device_info()
    logger.info(f"設備資訊: {device_info}")
    
    # 測試文字
    test_text = "這個APP很好用，但是最近常常閃退，希望可以改善一下！"
    
    # 測試分詞
    tokens = processor.tokenize(test_text)
    logger.info(f"分詞結果: {tokens}")
    
    # 測試批次分詞（大量資料）
    test_texts = [
        "介面設計很棒",
        "功能很多但是有點複雜",
        "會閃退，很煩",
        "速度很快，推薦使用",
        "客服回覆很慢"
    ] * 100  # 500 筆測試資料
    
    logger.info(f"\n測試批次分詞 ({len(test_texts)} 筆)...")
    
    start_time = time.time()
    
    batch_results = processor.batch_tokenize(test_texts, show_progress=True)
    
    elapsed_time = time.time() - start_time
    logger.info(f"批次分詞完成:")
    logger.info(f"  總筆數: {len(batch_results)}")
    logger.info(f"  耗時: {elapsed_time:.2f} 秒")
    logger.info(f"  速度: {len(test_texts)/elapsed_time:.1f} 筆/秒")
    
    # 顯示最終 GPU 記憶體使用
    if processor.device >= 0:
        processor._log_gpu_memory()
    
    # 清理快取
    processor.clear_gpu_cache()