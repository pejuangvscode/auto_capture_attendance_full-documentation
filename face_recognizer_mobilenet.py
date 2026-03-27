"""
MobileNetV2 Recognizer
Klasifikasi wajah menggunakan MobileNetV2 (PyTorch)
"""

import os
import cv2
import torch
import numpy as np
from PIL import Image
import config
from torchvision import transforms, models


class MobileNetV2Recognizer:
    """Class untuk mengenali wajah menggunakan MobileNetV2"""

    def __init__(self, model_path=config.MODEL_FILE):
        self.model_path = model_path
        self.device = torch.device("cuda" if config.USE_GPU and torch.cuda.is_available() else "cpu")
        self.model = None
        self.class_names = []
        self.img_size = config.MOBILENET_IMG_SIZE
        self.threshold = config.MOBILENET_CONFIDENCE_THRESHOLD

        self.transform = transforms.Compose([
            transforms.Resize((self.img_size, self.img_size)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

    def load_model(self, filepath=None):
        """Load model .pth"""
        model_path = filepath or self.model_path
        if not os.path.exists(model_path):
            print(f"⚠ File {model_path} tidak ditemukan")
            return False

        checkpoint = torch.load(model_path, map_location=self.device)
        class_names = checkpoint.get("class_names", [])
        img_size = checkpoint.get("img_size", self.img_size)

        if not class_names:
            print("⚠ class_names tidak ditemukan di model")
            return False

        self.class_names = class_names
        self.img_size = img_size

        self.model = models.mobilenet_v2(weights=None)
        self.model.classifier[1] = torch.nn.Linear(self.model.last_channel, len(self.class_names))
        self.model.load_state_dict(checkpoint["state_dict"], strict=True)
        self.model.to(self.device)
        self.model.eval()

        return True

    def _crop_face(self, frame, bbox):
        if bbox is None:
            return frame

        top, right, bottom, left = bbox
        h, w = frame.shape[:2]

        margin_y = int((bottom - top) * 0.3)
        margin_x = int((right - left) * 0.3)

        exp_top = max(0, top - margin_y)
        exp_bottom = min(h, bottom + margin_y)
        exp_left = max(0, left - margin_x)
        exp_right = min(w, right + margin_x)

        face_crop = frame[exp_top:exp_bottom, exp_left:exp_right].copy()
        return face_crop

    def _preprocess(self, face_img):
        if face_img is None or face_img.size == 0:
            return None
        rgb_img = cv2.cvtColor(face_img, cv2.COLOR_BGR2RGB)
        pil_img = Image.fromarray(rgb_img)
        tensor = self.transform(pil_img)
        return tensor

    def recognize_face(self, face_img, bbox=None):
        """Mengenali satu wajah dari gambar"""
        if self.model is None or len(self.class_names) == 0:
            return ("Unknown", 0.0)

        face_crop = self._crop_face(face_img, bbox)
        tensor = self._preprocess(face_crop)
        if tensor is None:
            return ("Unknown", 0.0)

        with torch.no_grad():
            logits = self.model(tensor.unsqueeze(0).to(self.device))
            probs = torch.softmax(logits, dim=1).cpu().numpy()[0]

        best_idx = int(np.argmax(probs))
        best_prob = float(probs[best_idx])

        if best_prob >= self.threshold:
            return (self.class_names[best_idx], best_prob)

        return ("Unknown", best_prob)

    def get_person_count(self):
        return len(self.class_names)
