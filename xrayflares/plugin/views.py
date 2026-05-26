from django.shortcuts import render
from django.http import HttpResponse 
from .models import Flux
from datetime import datetime
from .models import MyUser
from .forms import MyUserForm
from datetime import datetime
from django.views.generic import View
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
# Create your views here.
#123
def index(request):
	data= Flux.objects.values()
	now = datetime.now()
	flux = Flux(now, 1.0,"hello")
	flux.save()
	return HttpResponse(data,content_type='application/json')

class MyUserView(View):
	form_class = MyUserForm
	template_name = 'plugin/info.html'
	initial = {'key':'value'}

	def get(self,request, *args, **kwargs):
		id_key = self.kwargs['isbn']
		try:
			data= MyUser.objects.get(id=id_key)
			form= self.form_class(instance=data)
		except MyUser.DoesNotExist:
			form=self.form_class(initial=self.initial)
			#paciente_count = Paciente.objects.filter()
			id_key = 0 
		return  render(request, self.template_name, {'form':form,'id_key':id_key})
	def post(self,request,*args,**kwargs):
		if 'cancel_page_button' in request.POST:
			return HttpResponseRedirect('/cancelar')
		id_key = self.kwargs['id_key']

 ]
	###@method_decorator(login_required)
	def dispatch(self,*args,**kwargs):
		return super(MyUserView, self).dispatch(*args, **kwargs)
	#return HttpResponse(data,content_type='application/json')
	
