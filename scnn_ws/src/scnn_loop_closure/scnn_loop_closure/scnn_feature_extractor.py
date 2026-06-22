import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
import message_filters
from cv_bridge import CvBridge
import cv2
import numpy as np
import torch
import torch.nn as nn
from torchvision import models, transforms
from rtabmap_msgs.msg import GlobalDescriptor
from rclpy.qos import qos_profile_sensor_data

class SCNNFeatureExtractor(Node):
    def __init__(self):
        super().__init__('scnn_feature_extractor')
        self.bridge = CvBridge()
        
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        
        base_model = models.resnet50(weights=models.ResNet50_Weights.IMAGENET1K_V1) 
        self.scnn_model = nn.Sequential(*list(base_model.children())[:-1]).to(self.device)
        self.scnn_model.eval()

        self.transform = transforms.Compose([
            transforms.ToPILImage(),
            transforms.Resize((227, 227)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225]),
        ])

        self.rgb_sub = message_filters.Subscriber(self, Image, '/oakd/rgb/preview/image_raw', qos_profile=qos_profile_sensor_data)
        self.depth_sub = message_filters.Subscriber(self, Image, '/oakd/rgb/preview/depth', qos_profile=qos_profile_sensor_data)
        
        self.ts = message_filters.ApproximateTimeSynchronizer([self.rgb_sub, self.depth_sub], queue_size=100, slop=1.0)
        self.ts.registerCallback(self.sync_callback)

        self.desc_pub = self.create_publisher(GlobalDescriptor, '/global_descriptor', 10)

    def process_image(self, cv_img, is_depth=False):
        if is_depth:
            cv_img = cv2.normalize(cv_img, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
            cv_img = cv2.cvtColor(cv_img, cv2.COLOR_GRAY2RGB)
        
        tensor_img = self.transform(cv_img).unsqueeze(0).to(self.device)
        with torch.no_grad():
            features = self.scnn_model(tensor_img)
            features = torch.flatten(features, 1)
        return features

    def sync_callback(self, rgb_msg, depth_msg):
        cv_rgb = self.bridge.imgmsg_to_cv2(rgb_msg, "bgr8")
        cv_depth = self.bridge.imgmsg_to_cv2(depth_msg, "passthrough") 

        rgb_desc = self.process_image(cv_rgb, is_depth=False)
        depth_desc = self.process_image(cv_depth, is_depth=True)

        fused_desc = (rgb_desc + depth_desc) / 2.0
        fused_desc_np = fused_desc.cpu().numpy().flatten().astype(np.float32)

        desc_msg = GlobalDescriptor()
        desc_msg.header = rgb_msg.header 
        desc_msg.type = 0 
        desc_msg.info = fused_desc_np.tobytes()
        
        self.desc_pub.publish(desc_msg)
        self.get_logger().info('Published Fused Descriptor!')

def main(args=None):
    rclpy.init(args=args)
    node = SCNNFeatureExtractor()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()