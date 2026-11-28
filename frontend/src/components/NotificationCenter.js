import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { FiAlertCircle, FiCheckCircle, FiInfo, FiX } from 'react-icons/fi';

const iconMap = {
  success: FiCheckCircle,
  error: FiAlertCircle,
  warning: FiAlertCircle,
  info: FiInfo,
};

const NotificationCenter = ({ notifications = [], onDismiss }) => (
  <div className="notification-stack" aria-live="polite" aria-atomic="true">
    <AnimatePresence initial={false}>
      {notifications.map((notification) => {
        const Icon = iconMap[notification.type] || FiInfo;
        return (
          <motion.div
            key={notification.id}
            className={`notification-card notification-${notification.type || 'info'}`}
            initial={{ opacity: 0, y: -12, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -10, scale: 0.96 }}
            transition={{ duration: 0.2 }}
          >
            <div className="notification-icon">
              <Icon />
            </div>
            <div className="notification-content">
              <strong>{notification.title || 'Notification'}</strong>
              <p>{notification.message}</p>
            </div>
            <button type="button" className="notification-dismiss" onClick={() => onDismiss(notification.id)}>
              <FiX />
            </button>
          </motion.div>
        );
      })}
    </AnimatePresence>
  </div>
);

export default NotificationCenter;
