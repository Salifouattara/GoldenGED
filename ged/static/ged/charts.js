if (window.Chart) {
  JSON.parse(document.querySelector('#chart-data').textContent).forEach((group, index) => {
    new Chart(document.querySelector('#chart' + index), {
      type: index ? 'doughnut' : 'bar',
      data: {labels: Object.keys(group), datasets: [{data: Object.values(group), backgroundColor: ['#193e69','#edb521','#619495','#ad7646','#7580af','#819774','#8d6280'], borderRadius: 4}]},
      options: {responsive: true, maintainAspectRatio: false, plugins: {legend: {display: false}}, scales: index ? {} : {y: {beginAtZero: true,ticks: {precision: 0}},x:{ticks:{display:false}}}}
    });
  });
}
