// Wait for DOM to be fully loaded
document.addEventListener('DOMContentLoaded', function() {
    console.log('Initializing heat map...');
    
    const ctx = document.getElementById('heatmapChart').getContext('2d');
    
    const chartData = {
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
    };

// Chart configuration
const chartConfig = {
    type: 'line',
    data: chartData,
    options: {
        responsive: true,
        maintainAspectRatio: false,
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
                title: {
                    display: true,
                    text: 'People Count'
                },
                suggestedMax: 25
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
};

// Initialize the chart
const ctx = document.getElementById('heatmapChart').getContext('2d');
const heatmapChart = new Chart(ctx, chartConfig);

// Maximum number of data points to show
const MAX_DATA_POINTS = 50;

// Update chart with new data
function updateHeatmapChart(count, timestamp) {
    // Add new data point
    chartData.labels.push(new Date(timestamp));
    chartData.datasets[0].data.push(count);

    // Remove old data points if we exceed MAX_DATA_POINTS
    if (chartData.labels.length > MAX_DATA_POINTS) {
        chartData.labels.shift();
        chartData.datasets[0].data.shift();
    }

    // Update gradient based on current count
    const gradient = ctx.createLinearGradient(0, 0, 0, 400);
    if (count > 20) {
        gradient.addColorStop(0, 'rgba(220, 53, 69, 0.3)');
        gradient.addColorStop(1, 'rgba(220, 53, 69, 0)');
    } else if (count >= 10) {
        gradient.addColorStop(0, 'rgba(255, 193, 7, 0.3)');
        gradient.addColorStop(1, 'rgba(255, 193, 7, 0)');
    } else {
        gradient.addColorStop(0, 'rgba(72, 199, 116, 0.3)');
        gradient.addColorStop(1, 'rgba(72, 199, 116, 0)');
    }
    chartData.datasets[0].backgroundColor = gradient;

    // Update chart
    heatmapChart.update('none'); // Use 'none' mode for better performance
}

// Modify the existing updateDetectionStatus function
const originalUpdateDetectionStatus = window.updateDetectionStatus;
window.updateDetectionStatus = async function() {
    try {
        const response = await fetch('/get_count');
        const data = await response.json();
        
        // Update existing elements
        document.getElementById('peopleCount').textContent = data.count;
        document.getElementById('alarmStatus').textContent = data.alarm ? 'ACTIVE' : 'OFF';
        document.getElementById('alarmText').textContent = data.alarm ? 'Warning: Crowd Detected!' : 'Monitoring...';
        
        // Update threshold bar
        const thresholdPercentage = (data.count / 5) * 100;
        document.getElementById('thresholdFill').style.width = `${Math.min(thresholdPercentage, 100)}%`;
        document.getElementById('thresholdFill').classList.toggle('warning', data.alarm);
        document.getElementById('thresholdText').textContent = `Current: ${thresholdPercentage.toFixed(1)}% of threshold`;
        
        // Update alarm card style
        const alarmCard = document.getElementById('alarmCard');
        alarmCard.classList.toggle('alarm-active', data.alarm);
        
        // Handle alarm sound
        if (data.alarm) {
            playAlarm();
        } else {
            stopAlarm();
        }

        // Update heat map
        updateHeatmapChart(data.count, data.timestamp);
        
    } catch (error) {
        console.error('Error updating detection status:', error);
    }
};