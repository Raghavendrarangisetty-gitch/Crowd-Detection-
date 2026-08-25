// Initialize chart with time series support
let heatmapChart;

// Create and configure chart when DOM is loaded
document.addEventListener('DOMContentLoaded', () => {
    const ctx = document.getElementById('heatmapChart').getContext('2d');
    
    heatmapChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: [],
            datasets: [{
                label: 'People Count',
                data: [],
                fill: true,
                borderColor: '#4c79d5',
                backgroundColor: 'rgba(76, 121, 213, 0.1)',
                tension: 0.4,
                pointRadius: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            animation: {
                duration: 750
            },
            scales: {
                x: {
                    type: 'time',
                    time: {
                        unit: 'second',
                        displayFormats: {
                            second: 'HH:mm:ss'
                        }
                    },
                    title: {
                        display: true,
                        text: 'Time'
                    }
                },
                y: {
                    beginAtZero: true,
                    suggestedMax: 25,
                    title: {
                        display: true,
                        text: 'People Count'
                    }
                }
            },
            plugins: {
                legend: {
                    display: false
                },
                tooltip: {
                    mode: 'index',
                    intersect: false
                }
            }
        }
    });
    
    // Define the update function
    window.updateDetectionStatus = async function() {
        try {
            const response = await fetch('/get_count');
            const data = await response.json();
            
            // Update basic stats
            document.getElementById('peopleCount').textContent = data.count;
            // Update configured threshold shown in UI
            const configuredEl = document.getElementById('configuredThreshold');
            const currentThresholdVal = document.getElementById('currentThresholdVal');
            if (configuredEl) configuredEl.textContent = `${data.threshold || 5} people`;
            if (currentThresholdVal) currentThresholdVal.textContent = `${data.threshold || 5}`;
            const configuredMaxEl = document.getElementById('configuredMaxThreshold');
            if (configuredMaxEl) configuredMaxEl.textContent = `${data.max_threshold || 20} people`;
            document.getElementById('alarmStatus').textContent = data.alarm ? 'ACTIVE' : 'OFF';
            document.getElementById('alarmText').textContent = data.alarm ? 'Warning: Crowd Detected!' : 'Monitoring...';
            
            // Update threshold bar using server threshold
            const t = data.threshold || 5;
            const thresholdPercentage = Math.min((data.count / t) * 100, 100);
            const thresholdFillEl = document.getElementById('thresholdFill');
            if (thresholdFillEl) {
                thresholdFillEl.style.width = `${thresholdPercentage}%`;
                thresholdFillEl.classList.toggle('warning', data.alarm);
            }
            const thresholdTextEl = document.getElementById('thresholdText');
            if (thresholdTextEl) thresholdTextEl.textContent = `Current: ${thresholdPercentage.toFixed(1)}% of threshold (${t})`;
            
            // Update alarm state
            const alarmCard = document.getElementById('alarmCard');
            alarmCard.classList.toggle('alarm-active', data.alarm);
            
            // Handle alarm sound
            if (data.alarm && window.playAlarm) {
                window.playAlarm();
            } else if (!data.alarm && window.stopAlarm) {
                window.stopAlarm();
            }

            // Update chart
            const now = new Date();
            heatmapChart.data.labels.push(now);
            heatmapChart.data.datasets[0].data.push(data.count);

            // Keep last 50 points
            if (heatmapChart.data.labels.length > 50) {
                heatmapChart.data.labels.shift();
                heatmapChart.data.datasets[0].data.shift();
            }

            // Update color based on server max_threshold (for high risk) and threshold (for medium)
            const mt = data.max_threshold || 20;
            let color;
            if (data.count > mt) {
                color = 'rgba(220, 53, 69, 0.2)'; // Red for high risk
            } else if (data.count >= t) {
                color = 'rgba(255, 193, 7, 0.2)'; // Yellow for medium risk (between threshold and max)
            } else {
                color = 'rgba(72, 199, 116, 0.2)'; // Green for safe
            }
            heatmapChart.data.datasets[0].backgroundColor = color;

            // Update chart with animation
            heatmapChart.update('none');
            
        } catch (error) {
            console.error('Error updating detection status:', error);
        }
    };

    // Start the update loop
    setInterval(window.updateDetectionStatus, 1000);
});