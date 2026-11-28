import React from 'react';
import Modal from './Modal';
import DownloadTimetable from './DownloadTimetable';

const RoomDetailsModal = ({ isOpen, onClose, room, onExportExcel, onExportPdf }) => {
  if (!room) return null;

  return (
    <Modal isOpen={isOpen} onClose={onClose} title="Room Details" size="medium">
      <div className="room-details">
        <div className="detail-section">
          <h3>Basic Information</h3>
          <div className="detail-grid">
            <div className="detail-item">
              <label>Room Name</label>
              <span>{room.name || room.room_number}</span>
            </div>
            <div className="detail-item">
              <label>Room Number</label>
              <span>{room.room_number}</span>
            </div>
            <div className="detail-item">
              <label>Building</label>
              <span>{room.building}</span>
            </div>
            <div className="detail-item">
              <label>Floor</label>
              <span>{room.floor || 'Not specified'}</span>
            </div>
            <div className="detail-item">
              <label>Room Type</label>
              <span className={`type-badge type-${room.room_type}`}>
                {room.room_type === 'lab' ? 'Laboratory' : 'Lecture Hall'}
              </span>
            </div>
            <div className="detail-item">
              <label>Capacity</label>
              <span>{room.capacity} students</span>
            </div>
          </div>
        </div>

        <div className="detail-section">
          <h3>Equipment & Features</h3>
          <div className="equipment-grid">
            <div className="equipment-item">
              <span className="equipment-icon">📺</span>
              <span>Projector</span>
              <span className={`status ${room.has_projector ? 'available' : 'unavailable'}`}>
                {room.has_projector ? 'Available' : 'Not Available'}
              </span>
            </div>
            <div className="equipment-item">
              <span className="equipment-icon">📋</span>
              <span>Whiteboard</span>
              <span className={`status ${room.has_whiteboard ? 'available' : 'unavailable'}`}>
                {room.has_whiteboard ? 'Available' : 'Not Available'}
              </span>
            </div>
            <div className="equipment-item">
              <span className="equipment-icon">💻</span>
              <span>Computers</span>
              <span className={`status ${room.has_computers ? 'available' : 'unavailable'}`}>
                {room.has_computers ? 'Available' : 'Not Available'}
              </span>
            </div>
          </div>
        </div>

        {room.room_type === 'lab' && (
          <div className="detail-section">
            <h3>Lab Information</h3>
            <div className="lab-features">
              <div className="feature-item">
                <span className="feature-icon">🔬</span>
                <div>
                  <strong>Lab Support</strong>
                  <p>Specialized equipment and technical assistance available</p>
                </div>
              </div>
              <div className="feature-item">
                <span className="feature-icon">🧪</span>
                <div>
                  <strong>Experiment Space</strong>
                  <p>Dedicated area for practical experiments and research</p>
                </div>
              </div>
            </div>
          </div>
        )}
        <div style={{ display: 'flex', gap: 8, marginTop: 12 }}>
          <DownloadTimetable
            onExcel={() => onExportExcel && onExportExcel(room)}
            onPdf={() => onExportPdf && onExportPdf(room)}
            disabled={!room}
            loading={{ excel: false, pdf: false }}
          />
        </div>
      </div>
    </Modal>
  );
};

export default RoomDetailsModal;