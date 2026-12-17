#!/usr/bin/env python3
"""Compilador del Lenguaje Numerico (nombre provisional: NUM).

Lee un programa .num (una instruccion por linea, primer numero = opcode)
y genera un ejecutable nativo: traduce a C y compila con gcc.

Uso: ./compilar programa.num [-o salida] [--rapido]
     ./compilar --interactivo   (o sin argumentos: modo interactivo)
"""
import re
import subprocess
import sys
import tempfile
import os

RUNTIME = r'''
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
#include <ctype.h>
#include <sys/stat.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdint.h>
#include <limits.h>
#include <pthread.h>
#include <openssl/evp.h>
#include <openssl/rand.h>
#include <openssl/crypto.h>
#include <openssl/core_names.h>
#include <openssl/params.h>
#ifdef _OPENMP
#include <omp.h>
#endif
#ifdef NUM_RED
#include <netdb.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <fcntl.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#endif

typedef struct Value Value;
struct Value {
    int type; /* 0 numero, 1 texto, 2 lista, 3 arreglo compacto float32,
                 4 diccionario, 5 objeto, 6 clase */
    double num;
    char *str;
    Value *items;     /* lista: List*, diccionario: Dict*, objeto: Obj* */
    float *fa;        /* arreglo compacto: numeros float32 pegados en memoria */
    long long flen;   /* cuantos numeros tiene el arreglo compacto */
    long *ref;        /* conteo de referencias de valores en memoria dinamica */
};

/* ===== Excepciones (140-143): intentar / atrapar / lanzar =====
   Pila de marcos setjmp: lanzar un error salta al 141 (atrapar) mas
   cercano; si no hay ninguno, el programa se detiene con el mensaje,
   como antes. Los errores del runtime (division entre cero, clave que
   no existe, archivo que no existe, descarga fallida...) se lanzan asi
   y se pueden atrapar con 140/141. */
typedef struct ExcFrame { jmp_buf buf; struct ExcFrame *prev; int call_depth; } ExcFrame;
static int num_call_depth=0;
/* Recursion: sin tope chico; el programa corre en un hilo con pila
   de 1 GB (ver main generado) y este numero solo frena la recursion
   infinita antes de agotar esa pila, con error atrapable. */
#define NUM_MAX_CALL_DEPTH 100000
static ExcFrame *exc_top=NULL;
static char exc_msg[1024]="";
static void num_throw(const char *msg){
    char copia[1024];
    snprintf(copia,sizeof copia,"%s",msg?msg:"error");
    snprintf(exc_msg,sizeof exc_msg,"%s",copia);
    if(exc_top) longjmp(exc_top->buf,1);
    fprintf(stderr,"Error: %s\n",exc_msg);
    exit(1);
}
static void num_throwf(const char *fmt, ...){
    char buf[1024];
    va_list ap; va_start(ap,fmt);
    vsnprintf(buf,sizeof buf,fmt,ap);
    va_end(ap);
    num_throw(buf);
}
/* Asignaciones comprobadas: si no hay memoria, error atrapable en
   espanol en vez de seguir con un puntero nulo y tronar (segfault). */
static void *xmalloc(size_t n){
    void *p=malloc(n?n:1);
    if(!p) num_throw("sin memoria suficiente para completar la operacion");
    return p;
}
static void *xcalloc(size_t n,size_t sz){
    if(sz && n>SIZE_MAX/sz) num_throw("tamano demasiado grande: desbordaria la memoria");
    void *p=calloc(n?n:1,sz?sz:1);
    if(!p) num_throw("sin memoria suficiente para completar la operacion");
    return p;
}
static void *xrealloc(void *ptr,size_t n){
    void *p=realloc(ptr,n?n:1);
    if(!p) num_throw("sin memoria suficiente para completar la operacion");
    return p;
}
static char *xstrdup(const char *s){
    char *p=strdup(s?s:"");
    if(!p) num_throw("sin memoria suficiente para completar la operacion");
    return p;
}
static long long dim_ll(Value v,int op,const char *nombre,long long minimo,long long maximo);
static long long prod_ll(long long a,long long b,int op,const char *nombre);

/* Diccionario (120-127): pares clave(texto)/valor en memoria compartida,
   para que asignar un diccionario a otra variable comparta el mismo
   diccionario (como en Python). El puntero viaja en items. */
typedef struct { Value *pairs; int len; int cap; } Dict; /* len = num. de pares */
typedef struct { Value *items; int len; int cap; } List; /* lista compartida */
typedef struct { char *clase; Value campos; } Obj;   /* campos: diccionario */
typedef struct { char *nombre; int func; } Metodo;
typedef struct {
    char *nombre; char *padre;
    char **campos; int ncampos, capcampos;
    Metodo *metodos; int nmetodos, capmetodos;
} ClaseDef;
static ClaseDef *clases=NULL;
static int nclases=0, capclases=0;
static ClaseDef *clase_buscar(const char *nombre){
    for(int i=0;i<nclases;i++)
        if(!strcmp(clases[i].nombre,nombre)) return &clases[i];
    return NULL;
}

static Value num(double n){ Value v; v.type=0; v.num=n; v.str=NULL; v.items=NULL; v.fa=NULL; v.flen=0; v.ref=NULL; return v; }
static long *ref_new(void){ long *r=xmalloc(sizeof(long)); *r=1; return r; }
static Value txt_owned(char *s){
    Value v; v.type=1; v.num=0; v.str=s?s:xstrdup(""); v.items=NULL;
    v.fa=NULL; v.flen=0; v.ref=ref_new(); return v;
}
static Value txt(const char *s){ return txt_owned(xstrdup(s?s:"")); }
/* Texto literal del programa: vive en el binario, no se copia ni se libera
   (ref=NULL). Asi usar "hola" en un ciclo no fuga memoria. */
static Value txt_static(const char *s){
    Value v; v.type=1; v.num=0; v.str=(char*)(s?s:""); v.items=NULL;
    v.fa=NULL; v.flen=0; v.ref=NULL; return v;
}
/* Sin tope artificial: el limite de una lista es la RAM (y que su
   tamano quepa en un int, ~2147 millones de elementos). */
#define NUM_MAX_LISTA 2147483647
static Value lst_ll(long long n){
    if(n<0 || n>NUM_MAX_LISTA)
        num_throwf("el tamano de la lista no puede ser negativo (comando 26)");
    List *l=xcalloc(1,sizeof(List));
    l->len=(int)n; l->cap=(int)n;
    l->items=n>0?xcalloc((size_t)n,sizeof(Value)):NULL;
    for(long long i=0;i<n;i++) l->items[i]=num(0);
    Value v; v.type=2; v.num=0; v.str=NULL; v.items=(Value*)l;
    v.fa=NULL; v.flen=0; v.ref=ref_new(); return v;
}
static Value lst(int n){ return lst_ll(n); }
static List *list_ptr(Value v){ return (v.type==2&&v.items)?(List*)v.items:NULL; }
static int list_len(Value v){ List *l=list_ptr(v); return l?l->len:0; }
static Value *list_items(Value v){ List *l=list_ptr(v); return l?l->items:NULL; }
static Value val_retain(Value v){ if(v.ref) (*v.ref)++; return v; }
static void val_release_depth(Value v,int profundidad){
    if(!v.ref) return;
    if(--(*v.ref)>0) return;
    free(v.ref);
    if(profundidad>100000){
        /* Estructura anidadisima o ciclica: se deja esa memoria sin
           liberar antes que desbordar la pila al liberar. */
        return;
    }
    if(v.type==1||v.type==6){
        free(v.str);
    } else if(v.type==2){
        List *l=list_ptr(v);
        if(l){
            for(int i=0;i<l->len;i++) val_release_depth(l->items[i],profundidad+1);
            free(l->items); free(l);
        }
    } else if(v.type==3){
        free(v.fa);
    } else if(v.type==4){
        Dict *d=(Dict*)v.items;
        if(d){
            for(int i=0;i<d->len;i++){
                val_release_depth(d->pairs[2*i],profundidad+1);
                val_release_depth(d->pairs[2*i+1],profundidad+1);
            }
            free(d->pairs); free(d);
        }
    } else if(v.type==5){
        Obj *o=(Obj*)v.items;
        if(o){ val_release_depth(o->campos,profundidad+1); free(o->clase); free(o); }
    }
}
static void val_release(Value v){ val_release_depth(v,0); }
/* Guarda un valor nuevo (ya evaluado) soltando la referencia anterior.
   Asi reasignar en bucles no fuga y liberar una copia compartida con
   117 no invalida las demas copias. */
static void val_assign(Value *dest,Value nuevo){
    Value viejo=*dest;
    *dest=nuevo;
    val_release(viejo);
}
static void val_wipe_depth(Value v,int profundidad){
    if(profundidad>100000||!v.ref) return; /* literales estaticos no se tocan */
    if(v.type==1||v.type==6){
        if(v.str) OPENSSL_cleanse(v.str,strlen(v.str));
    } else if(v.type==2){
        List *l=list_ptr(v);
        if(l) for(int i=0;i<l->len;i++) val_wipe_depth(l->items[i],profundidad+1);
    } else if(v.type==3){
        if(v.fa&&v.flen>0) OPENSSL_cleanse(v.fa,(size_t)v.flen*sizeof(float));
    } else if(v.type==4){
        Dict *d=(Dict*)v.items;
        if(d) for(int i=0;i<d->len;i++){
            val_wipe_depth(d->pairs[2*i],profundidad+1);
            val_wipe_depth(d->pairs[2*i+1],profundidad+1);
        }
    } else if(v.type==5){
        Obj *o=(Obj*)v.items;
        if(o) val_wipe_depth(o->campos,profundidad+1);
    }
}
static double as_num(Value v){
    if(v.type==0) return v.num;
    if(v.type==1) return v.str?atof(v.str):0;
    if(v.type==3) return (double)v.flen;
    if(v.type==4) return v.items?((Dict*)v.items)->len:0;
    if(v.type==2) return list_len(v);
    return 0;
}
static long long dim_ll(Value v,int op,const char *nombre,long long minimo,long long maximo){
    double d=as_num(v);
    if(!isfinite(d) || d<(double)minimo || d>(double)maximo)
        num_throwf("%s debe ir de %lld a %lld (comando %d)",nombre,minimo,maximo,op);
    return (long long)d;
}
static long long prod_ll(long long a,long long b,int op,const char *nombre){
    long long r;
    if(a<0||b<0||__builtin_mul_overflow(a,b,&r))
        num_throwf("%s es demasiado grande (comando %d)",nombre,op);
    return r;
}
static char *as_str(Value v){
    if(v.type==1) return xstrdup(v.str?v.str:"");
    if(v.type==0){
        char buf[64];
        if(isfinite(v.num)&&v.num==floor(v.num) && fabs(v.num)<1e15) snprintf(buf,sizeof buf,"%.0f",v.num);
        else snprintf(buf,sizeof buf,"%g",v.num);
        return xstrdup(buf);
    }
    if(v.type==3) return xstrdup("[arreglo compacto]");
    if(v.type==4) return xstrdup("[diccionario]");
    if(v.type==5){ char buf[160]; snprintf(buf,sizeof buf,"[objeto %s]",v.items?((Obj*)v.items)->clase:"?"); return xstrdup(buf); }
    if(v.type==6){ char buf[160]; snprintf(buf,sizeof buf,"[clase %s]",v.str?v.str:""); return xstrdup(buf); }
    return xstrdup("[lista]");
}
static void print_val_depth(Value v, int newline, int profundidad){
    if(profundidad>100000){
        printf("[...]");
    } else if(v.type==3){
        if(v.flen<=32){
            printf("[");
            for(long long i=0;i<v.flen;i++){ if(i) printf(", "); printf("%g",(double)(v.fa?v.fa[i]:0)); }
            printf("]");
        } else {
            printf("[arreglo compacto de %lld numeros]", v.flen);
        }
    } else if(v.type==2){
        List *l=list_ptr(v);
        printf("[");
        if(l) for(int i=0;i<l->len;i++){ if(i) printf(", "); print_val_depth(l->items[i],0,profundidad+1); }
        printf("]");
    } else if(v.type==4){
        Dict *d=(Dict*)v.items;
        printf("{");
        if(d) for(int i=0;i<d->len;i++){
            if(i) printf(", ");
            printf("%s: ",d->pairs[2*i].str?d->pairs[2*i].str:"");
            print_val_depth(d->pairs[2*i+1],0,profundidad+1);
        }
        printf("}");
    } else if(v.type==5){
        Obj *o=(Obj*)v.items;
        printf("<%s ",o?o->clase:"?");
        if(o) print_val_depth(o->campos,0,profundidad+1);
        printf(">");
    } else if(v.type==6){
        printf("[clase %s]",v.str?v.str:"");
    } else {
        char *s=as_str(v); printf("%s",s); free(s);
    }
    if(newline) printf("\n");
    fflush(stdout);
}
static void print_val(Value v,int newline){ print_val_depth(v,newline,0); }
static int truthy(Value v){
    if(v.type==0) return v.num!=0;
    if(v.type==1) return v.str && v.str[0];
    if(v.type==3) return v.flen>0;
    if(v.type==4) return v.items && ((Dict*)v.items)->len>0;
    if(v.type==2) return list_len(v)>0;
    return v.items!=NULL;
}
static int cmp_vals(Value a, int op, Value b){
    /* op: 11 ==, 12 !=, 13 <, 14 >, 15 <=, 16 >= */
    if(a.type==1 && b.type==1){
        int c=strcmp(a.str?a.str:"",b.str?b.str:"");
        switch(op){case 11:return c==0;case 12:return c!=0;case 13:return c<0;
                   case 14:return c>0;case 15:return c<=0;case 16:return c>=0;}
    }
    if((op==11||op==12) && ((a.type==1)!=(b.type==1))){
        /* Un texto que no es numero nunca es igual a un numero:
           antes "-" == 0 era verdadero y eso escondia errores. */
        Value t=a.type==1?a:b;
        const char *str=t.str?t.str:"";
        char *end=NULL;
        (void)strtod(str,&end);
        if(end==str || *end!=0) return op==12;
    }
    if(op==50) return truthy(a)&&truthy(b);
    if(op==51) return truthy(a)||truthy(b);
    if(op==53) return truthy(a)!=truthy(b);
    double x=as_num(a), y=as_num(b);
    switch(op){case 11:return x==y;case 12:return x!=y;case 13:return x<y;
               case 14:return x>y;case 15:return x<=y;case 16:return x>=y;}
    return 0;
}
static Value concat_val(Value a, Value b){
    char *sa=as_str(a), *sb=as_str(b);
    size_t la=strlen(sa), lb=strlen(sb);
    if(la>SIZE_MAX-lb-1){
        free(sa); free(sb);
        num_throw("el texto resultante es demasiado grande para la memoria (comando 30)");
    }
    char *r=xmalloc(la+lb+1);
    memcpy(r,sa,la); memcpy(r+la,sb,lb+1); free(sa); free(sb);
    return txt_owned(r);
}
static double div_val(Value a, Value b){ /* 6: division entre cero = error atrapable */
    double y=as_num(b);
    if(y==0) num_throw("division entre cero (comando 6)");
    return as_num(a)/y;
}
static double mod_val(Value a, Value b){ /* 7 */
    double y=as_num(b);
    if(y==0) num_throw("resto entre cero (comando 7)");
    return fmod(as_num(a),y);
}
static void throw_val(Value v){ /* 142 valor: lanzar un error propio */
    char *m=as_str(v);
    num_throw(m);
}
static Value input_num(void){
    double d=0; if(scanf("%lf",&d)!=1) d=0;
    int c; while((c=getchar())!='\n' && c!=EOF){}
    return num(d);
}
static Value input_txt(void){
    char *buf=NULL; size_t cap=0;
    ssize_t n=getline(&buf,&cap,stdin);
    if(n<0){ free(buf); return txt(""); }
    buf[strcspn(buf,"\r\n")]=0;
    return txt_owned(buf);
}
static Value arr_get(Value a, Value idx){ /* 28 vX listaOTexto indice */
    long long i=dim_ll(idx,28,"el indice",LLONG_MIN/4,LLONG_MAX/4);
    if(a.type==2){
        List *l=list_ptr(a);
        if(!l||i<0||i>=l->len)
            num_throwf("indice %lld fuera de la lista (tiene %d elementos, "
                       "indices 0 a %d) en el comando 28",i,l?l->len:0,(l?l->len:0)-1);
        return val_retain(l->items[i]);
    }
    if(a.type==3){
        if(i<0||i>=a.flen)
            num_throwf("indice %lld fuera del arreglo compacto (tiene %lld numeros) "
                       "en el comando 28",i,a.flen);
        return num(a.fa?a.fa[i]:0);
    }
    if(a.type==1){
        const char *txto=a.str?a.str:"";
        long long n=(long long)strlen(txto);
        if(i<0||i>=n)
            num_throwf("indice %lld fuera del texto (tiene %lld letras) en el comando 28",i,n);
        char s[2]={txto[i],0}; return txt(s);
    }
    num_throw("el comando 28 necesita una lista, un texto o un arreglo compacto");
    return num(0);
}
static void arr_set(Value *a, Value idx, Value val){ /* 27/42: lista[indice]=valor */
    long long i=dim_ll(idx,27,"el indice",0,2147483646LL);
    if(a->type!=2){
        /* Como antes, guardar en algo que no es lista lo vuelve lista. */
        val_assign(a,lst_ll(0));
    }
    List *l=list_ptr(*a);
    if(i>=l->cap){
        long long nc=l->cap?l->cap:8;
        while(nc<=i){
            if(nc>2147483647LL/2){ nc=i+1; break; }
            nc*=2;
        }
        l->items=xrealloc(l->items,(size_t)nc*sizeof(Value));
        for(long long k=l->cap;k<nc;k++) l->items[k]=num(0);
        l->cap=(int)nc;
    }
    if(i>=l->len){
        for(long long k=l->len;k<i;k++) l->items[k]=num(0);
        l->len=(int)(i+1);
    }
    val_assign(&l->items[i],val_retain(val));
}
static Value len_val(Value v){
    if(v.type==4) return num(v.items?((Dict*)v.items)->len:0);
    if(v.type==3) return num((double)v.flen);
    if(v.type==2) return num(list_len(v));
    if(v.type==1) return num(v.str?strlen(v.str):0);
    return num(0);
}
static Value rand_val(Value maxv){
    static int seeded=0;
    if(!seeded){ srand((unsigned)time(NULL)); seeded=1; }
    double md=as_num(maxv);
    if(!isfinite(md)||md<0)
        num_throw("el maximo del aleatorio debe ser un numero positivo (comando 33)");
    if(md<=1) return num(0);
    double u=((double)rand()*(double)RAND_MAX+(double)rand())
             /((double)RAND_MAX*(double)RAND_MAX+1.0);
    return num(floor(u*md));
}
static double bit_shift(double a,double b,int op){
    if(!isfinite(a)||!isfinite(b)||a<-(double)LLONG_MAX||a>(double)LLONG_MAX)
        num_throwf("numero fuera de rango para bits (comando %d)",op);
    long long n=(long long)b;
    if(n<0||n>63)
        num_throwf("el corrimiento de bits debe ir de 0 a 63 (comando %d)",op);
    long long x=(long long)a;
    if(op==56){
        if(x!=0 && ((x>0 && x>(LLONG_MAX>>n)) || (x<0 && x<(LLONG_MIN>>n))))
            num_throw("el corrimiento a la izquierda desborda el entero (comando 56)");
        return (double)(x<<n);
    }
    return (double)(x>>n);
}
/* ===== Diccionarios (120-127) y clases/objetos (130-139) =====
   Diccionario: guardar datos con nombre (clave de texto -> valor).
   Clase: molde con campos y metodos; los metodos son funciones 22-25
   cuyo primer parametro es el objeto. Herencia simple: una clase puede
   heredar campos y metodos de otra (137). */
static Value dict_val(Dict *d){
    Value v; v.type=4; v.num=0; v.str=NULL; v.items=(Value*)d;
    v.fa=NULL; v.flen=0; v.ref=ref_new(); return v;
}
static Dict *dict_check(Value v, int op){
    if(v.type!=4||!v.items)
        num_throwf("el comando %d necesita un diccionario (creado con 120)",op);
    return (Dict*)v.items;
}
static int dict_indice(Dict *d, const char *clave){
    for(int i=0;i<d->len;i++)
        if(!strcmp(d->pairs[2*i].str,clave)) return i;
    return -1;
}
static Value dict_create(void){ /* 120 vX */
    Dict *d=xcalloc(1,sizeof(Dict));
    return dict_val(d);
}
static void dict_set_cstr(Value dv,const char *clave,Value val,int op){
    Dict *d=dict_check(dv,op);
    int i=dict_indice(d,clave);
    if(i>=0){ val_assign(&d->pairs[2*i+1],val_retain(val)); return; }
    if(d->len>=d->cap){
        long long ncl=d->cap?(long long)d->cap*2:8;
        if(ncl>2147483647LL) num_throw("sin memoria para mas claves en el diccionario");
        int nc=(int)ncl;
        d->pairs=xrealloc(d->pairs,sizeof(Value)*2*(size_t)nc);
        d->cap=nc;
    }
    d->pairs[2*d->len]=txt(clave);
    d->pairs[2*d->len+1]=val_retain(val);
    d->len++;
}
static void dict_set(Value dv, Value clavev, Value val){ /* 121 vX "clave" valor */
    char *clave=as_str(clavev);
    dict_set_cstr(dv,clave,val,121);
    free(clave);
}
static Value dict_get(Value dv, Value clavev){ /* 122 vX diccionario "clave" */
    Dict *d=dict_check(dv,122);
    char *clave=as_str(clavev);
    int i=dict_indice(d,clave);
    if(i<0){
        char buf[512];
        snprintf(buf,sizeof buf,"la clave \"%s\" no existe en el diccionario (comando 122)",clave);
        free(clave);
        num_throw(buf);
    }
    free(clave);
    return val_retain(d->pairs[2*i+1]);
}
static Value dict_get_def(Value dv, Value clavev, Value def){ /* 127 */
    Dict *d=dict_check(dv,127);
    char *clave=as_str(clavev);
    int i=dict_indice(d,clave);
    free(clave);
    return i>=0 ? val_retain(d->pairs[2*i+1]) : val_retain(def);
}
static int dict_has_cstr(Value dv,const char *clave,int op){
    Dict *d=dict_check(dv,op);
    return dict_indice(d,clave)>=0;
}
static Value dict_has(Value dv, Value clavev){ /* 123 */
    char *clave=as_str(clavev);
    int ok=dict_has_cstr(dv,clave,123);
    free(clave);
    return num(ok);
}
static void dict_del(Value dv, Value clavev){ /* 124 vX "clave" */
    Dict *d=dict_check(dv,124);
    char *clave=as_str(clavev);
    int i=dict_indice(d,clave);
    if(i<0){
        char buf[512];
        snprintf(buf,sizeof buf,"la clave \"%s\" no existe en el diccionario (comando 124)",clave);
        free(clave);
        num_throw(buf);
    }
    free(clave);
    val_release(d->pairs[2*i]);
    val_release(d->pairs[2*i+1]);
    memmove(&d->pairs[2*i],&d->pairs[2*i+2],sizeof(Value)*2*(d->len-i-1));
    d->len--;
}
static Value dict_keys(Value dv){ /* 126 vX diccionario: lista de claves */
    Dict *d=dict_check(dv,126);
    Value r=lst(d->len);
    List *l=list_ptr(r);
    for(int i=0;i<d->len;i++) l->items[i]=txt(d->pairs[2*i].str);
    return r;
}
/* --- clases --- */
static Value clase_val(const char *nombre){
    Value v; v.type=6; v.num=0; v.str=xstrdup(nombre); v.items=NULL;
    v.fa=NULL; v.flen=0; v.ref=ref_new(); return v;
}
static void nombre_valido(const char *nombre,int op){
    if(!nombre||!nombre[0])
        num_throwf("el nombre no puede estar vacio (comando %d)",op);
}
static ClaseDef *clase_de_valor(Value v, int op){
    if(v.type==6){
        ClaseDef *c=clase_buscar(v.str);
        if(c) return c;
    }
    num_throwf("el comando %d necesita una clase (creada con 130)",op);
    return NULL;
}
static Value clase_define(Value nombrev){ /* 130 vX "Nombre": definir clase */
    char *nombre=as_str(nombrev);
    nombre_valido(nombre,130);
    ClaseDef *c=clase_buscar(nombre);
    if(!c){
        if(nclases>=capclases){
            capclases=capclases?capclases*2:16;
            clases=xrealloc(clases,sizeof(ClaseDef)*(size_t)capclases);
        }
        c=&clases[nclases++];
        memset(c,0,sizeof *c);
        c->nombre=xstrdup(nombre);
    }
    /* si la clase ya existe (ej. la definio un modulo importado),
       130 regresa la misma sin borrar campos ni metodos */
    Value r=clase_val(nombre);
    free(nombre);
    return r;
}
static void clase_campo(Value cv, Value campov){ /* 131 vClase "campo" */
    ClaseDef *c=clase_de_valor(cv,131);
    char *campo=as_str(campov);
    nombre_valido(campo,131);
    for(int i=0;i<c->ncampos;i++)
        if(!strcmp(c->campos[i],campo)){ free(campo); return; }
    if(c->ncampos>=c->capcampos){
        c->capcampos=c->capcampos?c->capcampos*2:8;
        c->campos=xrealloc(c->campos,sizeof(char*)*(size_t)c->capcampos);
    }
    c->campos[c->ncampos++]=campo;
}
static void clase_metodo(Value cv, Value nombrev, Value funcv){ /* 132 vClase "metodo" numFuncion */
    ClaseDef *c=clase_de_valor(cv,132);
    char *nombre=as_str(nombrev);
    nombre_valido(nombre,132);
    long long func_ll=dim_ll(funcv,132,"el numero de funcion",0,2147483647LL);
    int func=(int)func_ll;
    for(int i=0;i<c->nmetodos;i++)
        if(!strcmp(c->metodos[i].nombre,nombre)){
            c->metodos[i].func=func; free(nombre); return;
        }
    if(c->nmetodos>=c->capmetodos){
        c->capmetodos=c->capmetodos?c->capmetodos*2:8;
        c->metodos=xrealloc(c->metodos,sizeof(Metodo)*(size_t)c->capmetodos);
    }
    c->metodos[c->nmetodos].nombre=nombre; nombre=NULL;
    c->metodos[c->nmetodos].func=func;
    c->nmetodos++;
}
static void clase_hereda(Value cv, Value padrev){ /* 137 vHija vPadre */
    ClaseDef *c=clase_de_valor(cv,137);
    ClaseDef *p=clase_de_valor(padrev,137);
    if(c==p) num_throw("una clase no puede heredar de si misma (comando 137)");
    for(ClaseDef *x=p;x&&x->padre;x=clase_buscar(x->padre))
        if(!strcmp(x->padre,c->nombre))
            num_throw("esa herencia crearia un ciclo de clases (comando 137)");
    free(c->padre); c->padre=xstrdup(p->nombre);
}
static void campos_de_clase(ClaseDef *c, Value campos, int profundidad){
    if(!c||profundidad>100000) return;
    if(c->padre) campos_de_clase(clase_buscar(c->padre),campos,profundidad+1);
    for(int i=0;i<c->ncampos;i++)
        if(!dict_has_cstr(campos,c->campos[i],133))
            dict_set_cstr(campos,c->campos[i],num(0),133);
}
static Value objeto_val(Obj *o){
    Value v; v.type=5; v.num=0; v.str=NULL; v.items=(Value*)o;
    v.fa=NULL; v.flen=0; v.ref=ref_new(); return v;
}
static Value objeto_create(Value cv){ /* 133 vX vClase [args para "crear"] */
    ClaseDef *c=clase_de_valor(cv,133);
    Obj *o=xcalloc(1,sizeof(Obj));
    o->clase=xstrdup(c->nombre);
    o->campos=dict_create();
    campos_de_clase(c,o->campos,0);
    return objeto_val(o);
}
static Obj *objeto_check(Value v, int op){
    if(v.type!=5||!v.items)
        num_throwf("el comando %d necesita un objeto (creado con 133)",op);
    return (Obj*)v.items;
}
static Value objeto_get(Value ov, Value campov){ /* 134 vX objeto "campo" */
    Obj *o=objeto_check(ov,134);
    char *campo=as_str(campov);
    Dict *d=(Dict*)o->campos.items;
    int i=dict_indice(d,campo);
    if(i<0){
        char buf[512];
        snprintf(buf,sizeof buf,"el objeto %s no tiene el campo \"%s\" (comando 134)",
                 o->clase,campo);
        free(campo);
        num_throw(buf);
    }
    free(campo);
    return val_retain(d->pairs[2*i+1]);
}
static void objeto_set(Value ov, Value campov, Value val){ /* 135 objeto "campo" valor */
    Obj *o=objeto_check(ov,135);
    dict_set(o->campos,campov,val); /* campo nuevo se agrega, como en Python */
}
static int metodo_buscar(ClaseDef *c, const char *nombre, int profundidad){
    if(!c||profundidad>100000) return -1;
    for(int i=0;i<c->nmetodos;i++)
        if(!strcmp(c->metodos[i].nombre,nombre)) return c->metodos[i].func;
    if(c->padre) return metodo_buscar(clase_buscar(c->padre),nombre,profundidad+1);
    return -1;
}
/* Llamada dinamica por numero de funcion (la genera el compilador):
   sirve para metodos. args[0] es el objeto. */
static Value call_func_num(int numero, Value *args, int nargs);
static Value objeto_call(Value ov, Value metodov, Value *args, int nargs){
    /* 136 vX objeto "metodo" argumentos... */
    Obj *o=objeto_check(ov,136);
    char *metodo=as_str(metodov);
    int func=metodo_buscar(clase_buscar(o->clase),metodo,0);
    if(func<0){
        char buf[512];
        snprintf(buf,sizeof buf,"el objeto %s no tiene el metodo \"%s\" (comando 136)",
                 o->clase,metodo);
        free(metodo);
        num_throw(buf);
    }
    free(metodo);
    Value *todos=xmalloc(sizeof(Value)*((size_t)nargs+1));
    todos[0]=ov;
    for(int i=0;i<nargs;i++) todos[i+1]=args[i];
    Value r=call_func_num(func,todos,nargs+1);
    free(todos);
    return r;
}
static void objeto_crear_si_hay(Value ov, Value *args, int nargs){
    /* Si la clase tiene metodo "crear", 133 lo llama como constructor. */
    Obj *o=(Obj*)ov.items;
    int func=metodo_buscar(clase_buscar(o->clase),"crear",0);
    if(func<0){
        if(nargs>0)
            num_throwf("la clase %s no tiene metodo \"crear\" para recibir "
                       "argumentos al crear el objeto (comando 133)",o->clase);
        return;
    }
    Value *todos=xmalloc(sizeof(Value)*((size_t)nargs+1));
    todos[0]=ov;
    for(int i=0;i<nargs;i++) todos[i+1]=args[i];
    call_func_num(func,todos,nargs+1);
    free(todos);
}
static Value objeto_es(Value ov, Value nombrev){ /* 138 vX objeto "Clase" */
    Obj *o=objeto_check(ov,138);
    char *nombre=as_str(nombrev);
    ClaseDef *c=clase_buscar(o->clase);
    int ok=0;
    for(int prof=0;c&&prof<100000;prof++){
        if(!strcmp(c->nombre,nombre)){ ok=1; break; }
        c=c->padre?clase_buscar(c->padre):NULL;
    }
    free(nombre);
    return num(ok);
}
static Value objeto_clase(Value ov){ /* 139 vX objeto: nombre de su clase */
    Obj *o=objeto_check(ov,139);
    return txt(o->clase);
}

/* ===== Graficos: lienzo en memoria, se guarda como imagen PPM ===== */
static int gfx_w=0, gfx_h=0;
static unsigned char *gfx_px=NULL;
static unsigned char gfx_r=255, gfx_g=255, gfx_b=255;
static void gfx_canvas(Value wv, Value hv){
    long long w=dim_ll(wv,60,"el ancho del lienzo",1,2147483647LL);
    long long h=dim_ll(hv,60,"el alto del lienzo",1,2147483647LL);
    if(w>0 && h>(long long)(SIZE_MAX/3)/(long long)w)
        num_throw("el lienzo es demasiado grande para la memoria (comando 60)");
    unsigned char *nuevo=xcalloc((size_t)w*(size_t)h*3,1);
    gfx_w=(int)w; gfx_h=(int)h;
    free(gfx_px); gfx_px=nuevo;
}
static int gfx_coord(Value v,int op){
    return (int)dim_ll(v,op,"la coordenada",-2147483647LL,2147483647LL);
}
static unsigned char gfx_byte(Value v){
    double d=as_num(v);
    if(!isfinite(d)) num_throw("el color debe ser un numero de 0 a 255");
    if(d<0)d=0; if(d>255)d=255;
    return (unsigned char)d;
}
static void gfx_color(Value r, Value g, Value b){
    gfx_r=gfx_byte(r); gfx_g=gfx_byte(g); gfx_b=gfx_byte(b);
}
static void gfx_plot(int x,int y){
    if(!gfx_px||x<0||y<0||x>=gfx_w||y>=gfx_h) return;
    size_t i=((size_t)y*gfx_w+x)*3;
    gfx_px[i]=gfx_r; gfx_px[i+1]=gfx_g; gfx_px[i+2]=gfx_b;
}
static void gfx_pixel(Value x, Value y){ gfx_plot(gfx_coord(x,62),gfx_coord(y,62)); }
static void gfx_line(Value xv1,Value yv1,Value xv2,Value yv2){
    double x1=as_num(xv1),y1=as_num(yv1),x2=as_num(xv2),y2=as_num(yv2);
    if(!isfinite(x1)||!isfinite(y1)||!isfinite(x2)||!isfinite(y2))
        num_throw("las coordenadas de la linea deben ser numeros finitos (comando 63)");
    if(!gfx_px) return;
    /* Recorte Liang-Barsky al lienzo: una linea con coordenadas
       enormes no puede dejar el programa dibujando miles de millones
       de puntos fuera de la imagen. */
    double dx=x2-x1, dy=y2-y1, t0=0, t1=1;
    double p_[4]={-dx,dx,-dy,dy};
    double q_[4]={x1-(0), (gfx_w-1)-x1, y1-(0), (gfx_h-1)-y1};
    for(int i=0;i<4;i++){
        if(p_[i]==0){ if(q_[i]<0) return; }
        else {
            double r=q_[i]/p_[i];
            if(p_[i]<0){ if(r>t1)return; if(r>t0)t0=r; }
            else { if(r<t0)return; if(r<t1)t1=r; }
        }
    }
    int ix1=(int)lround(x1+t0*dx), iy1=(int)lround(y1+t0*dy);
    int ix2=(int)lround(x1+t1*dx), iy2=(int)lround(y1+t1*dy);
    int ddx=abs(ix2-ix1), sx=ix1<ix2?1:-1, ddy=-abs(iy2-iy1), sy=iy1<iy2?1:-1;
    int err=ddx+ddy;
    for(;;){ gfx_plot(ix1,iy1); if(ix1==ix2&&iy1==iy2)break;
        int e2=2*err; if(e2>=ddy){err+=ddy;ix1+=sx;} if(e2<=ddx){err+=ddx;iy1+=sy;} }
}
static void gfx_rect(Value xv,Value yv,Value wv,Value hv,int fill){
    long long x=dim_ll(xv,fill?65:64,"la x del rectangulo",-2147483647LL,2147483647LL);
    long long y=dim_ll(yv,fill?65:64,"la y del rectangulo",-2147483647LL,2147483647LL);
    long long w=dim_ll(wv,fill?65:64,"el ancho del rectangulo",0,2147483647LL);
    long long h=dim_ll(hv,fill?65:64,"el alto del rectangulo",0,2147483647LL);
    if(!gfx_px||w==0||h==0) return;
    long long x0=x<0?0:x, y0=y<0?0:y;
    long long x1=x+w>gfx_w?gfx_w:x+w, y1=y+h>gfx_h?gfx_h:y+h;
    for(long long j=y0;j<y1;j++) for(long long i=x0;i<x1;i++)
        if(fill||i==x||j==y||i==x+w-1||j==y+h-1) gfx_plot((int)i,(int)j);
}
static void gfx_circle(Value cxv,Value cyv,Value rv,int fill){
    long long cx=dim_ll(cxv,fill?67:66,"el centro x del circulo",-2147483647LL,2147483647LL);
    long long cy=dim_ll(cyv,fill?67:66,"el centro y del circulo",-2147483647LL,2147483647LL);
    long long r=dim_ll(rv,fill?67:66,"el radio del circulo",0,2147483647LL);
    if(!gfx_px) return;
    long long x0=cx-r<0?0:cx-r, x1=cx+r>=gfx_w?gfx_w-1:cx+r;
    long long y0=cy-r<0?0:cy-r, y1=cy+r>=gfx_h?gfx_h-1:cy+r;
    __int128 rr=(__int128)r*r, r1=r>0?(__int128)(r-1)*(r-1):0;
    for(long long y=y0;y<=y1;y++) for(long long x=x0;x<=x1;x++){
        __int128 dx=x-cx, dy=y-cy, d=dx*dx+dy*dy;
        if(fill ? d<=rr : (d<=rr && d>=r1)) gfx_plot((int)x,(int)y);
    }
}
static void gfx_clear(Value r,Value g,Value b){
    unsigned char sr=gfx_r,sg=gfx_g,sb=gfx_b;
    gfx_color(r,g,b);
    for(int y=0;y<gfx_h;y++) for(int x=0;x<gfx_w;x++) gfx_plot(x,y);
    gfx_r=sr; gfx_g=sg; gfx_b=sb;
}
static void gfx_save(Value name){
    char *fn=as_str(name);
    FILE *f=fopen(fn,"wb");
    if(!f){ char buf[512]; snprintf(buf,sizeof buf,"no se pudo guardar la imagen: %s (comando 69)",fn); free(fn); num_throw(buf); }
    fprintf(f,"P6\n%d %d\n255\n",gfx_w,gfx_h);
    if(gfx_px) fwrite(gfx_px,1,(size_t)gfx_w*gfx_h*3,f);
    fclose(f); free(fn);
}

/* ===== IA: matematicas para redes neuronales y datos ===== */
static double sigmoid_d(double x){ return 1.0/(1.0+exp(-x)); }
static Value ai_dot(Value a, Value b){
    if(a.type!=2||b.type!=2) return num(0);
    List *la=list_ptr(a),*lb=list_ptr(b);
    double s=0; int n=la->len<lb->len?la->len:lb->len;
    for(int i=0;i<n;i++) s+=as_num(la->items[i])*as_num(lb->items[i]);
    return num(s);
}
static Value ai_softmax(Value a){
    if(a.type!=2) return num(0);
    List *la=list_ptr(a);
    Value r=lst(la->len); List *lr=list_ptr(r);
    double mx=-1e300,sum=0;
    for(int i=0;i<la->len;i++){ double x=as_num(la->items[i]); if(x>mx)mx=x; }
    for(int i=0;i<la->len;i++){ double e=exp(as_num(la->items[i])-mx); lr->items[i]=num(e); sum+=e; }
    if(sum>0) for(int i=0;i<la->len;i++) lr->items[i]=num(as_num(lr->items[i])/sum);
    return r;
}
static Value ai_argmax(Value a){
    if(a.type!=2||list_len(a)==0) return num(0);
    List *la=list_ptr(a); int best=0;
    for(int i=1;i<la->len;i++) if(as_num(la->items[i])>as_num(la->items[best])) best=i;
    return num(best);
}
static Value ai_mean(Value a){
    if(a.type!=2||list_len(a)==0) return num(0);
    List *la=list_ptr(a); double s=0;
    for(int i=0;i<la->len;i++) s+=as_num(la->items[i]);
    return num(s/la->len);
}
static Value ai_std(Value a){
    if(a.type!=2||list_len(a)==0) return num(0);
    List *la=list_ptr(a);
    double m=as_num(ai_mean(a)),s=0;
    for(int i=0;i<la->len;i++){ double d=as_num(la->items[i])-m; s+=d*d; }
    return num(sqrt(s/la->len));
}
static Value ai_normalize(Value a){
    if(a.type!=2) return num(0);
    List *la=list_ptr(a);
    double m=as_num(ai_mean(a)),sd=as_num(ai_std(a));
    Value r=lst(la->len); List *lr=list_ptr(r);
    for(int i=0;i<la->len;i++) lr->items[i]=num(sd>0?(as_num(la->items[i])-m)/sd:0);
    return r;
}
static int cmp_double(const void *pa,const void *pb){
    double x=*(const double*)pa,y=*(const double*)pb;
    return (x>y)-(x<y);
}
static Value ai_sort(Value a){
    if(a.type!=2) return num(0);
    List *la=list_ptr(a);
    double *tmp=xmalloc(sizeof(double)*(la->len>0?la->len:1));
    for(int i=0;i<la->len;i++) tmp[i]=as_num(la->items[i]);
    qsort(tmp,la->len,sizeof(double),cmp_double);
    Value r=lst(la->len); List *lr=list_ptr(r);
    for(int i=0;i<la->len;i++) lr->items[i]=num(tmp[i]);
    free(tmp); return r;
}
static Value ai_shuffle(Value a){
    if(a.type!=2) return num(0);
    static int seeded=0;
    if(!seeded){ srand((unsigned)time(NULL)); seeded=1; }
    List *la=list_ptr(a);
    Value r=lst(la->len); List *lr=list_ptr(r);
    for(int i=0;i<la->len;i++) lr->items[i]=val_retain(la->items[i]);
    for(int i=la->len-1;i>0;i--){ int j=rand()%(i+1); Value t=lr->items[i]; lr->items[i]=lr->items[j]; lr->items[j]=t; }
    return r;
}
static Value ai_neuron(Value pesos, Value entradas, Value sesgo){
    return num(sigmoid_d(as_num(ai_dot(pesos,entradas))+as_num(sesgo)));
}
static Value ai_matvec(Value m, Value v){
    if(m.type!=2) return num(0);
    List *lm=list_ptr(m);
    Value r=lst(lm->len); List *lr=list_ptr(r);
    for(int i=0;i<lm->len;i++) lr->items[i]=ai_dot(lm->items[i],v);
    return r;
}
static Value ai_mse(Value a, Value b){
    if(a.type!=2||b.type!=2) return num(0);
    List *la=list_ptr(a),*lb=list_ptr(b);
    int n=la->len<lb->len?la->len:lb->len; if(n==0) return num(0);
    double s=0;
    for(int i=0;i<n;i++){ double d=as_num(la->items[i])-as_num(lb->items[i]); s+=d*d; }
    return num(s/n);
}

/* ===== Arreglos compactos (90-99): float32 contiguos, 4 bytes por numero =====
   Una lista guarda cada numero en una caja grande; un arreglo compacto guarda
   solo los numeros pegados. 250 millones de pesos = ~1 GB en compacto. */
static void farr_die(const char *msg){ num_throw(msg); }
/* Sin tope artificial: el limite de un arreglo compacto es la RAM. */
#define NUM_MAX_COMPACTO 9000000000000000000LL
static float *farr_alloc(long long n, const char *que){
    if(n<0) farr_die("el tamano del arreglo compacto no puede ser negativo (comando 90)");
    if(n>(long long)(SIZE_MAX/sizeof(float)))
        num_throwf("sin memoria para %s de %lld numeros (%.0f MB): no cabe "
                   "en la memoria de esta computadora.",que,n,
                   (double)n*sizeof(float)/1048576.0);
    float *p = n>0 ? calloc((size_t)n, sizeof(float)) : NULL;
    if(n>0 && !p){
        num_throwf("sin memoria para %s de %lld numeros (%.0f MB). "
                       "La computadora no tiene RAM suficiente.",
                que, n, (double)n*sizeof(float)/1048576.0);
    }
    return p;
}
static Value farr_val(float *p, long long n){
    Value v; v.type=3; v.num=0; v.str=NULL; v.items=NULL;
    v.fa=p; v.flen=n; v.ref=ref_new(); return v;
}
/* Guarda el arreglo nuevo en *dest soltando la referencia anterior.
   Si otra variable comparte el arreglo viejo, sigue valido para ella.
   El arreglo nuevo ya debe estar calculado (asi 96 v1 v1 funciona). */
static void farr_assign(Value *dest, float *p, long long n){
    val_assign(dest,farr_val(p,n));
}
static void farr_check(Value a, int op){
    if(a.type!=3 || (a.flen>0&&!a.fa) || a.flen<0){
        num_throwf("el comando %d necesita un arreglo compacto "
                       "(creado con 90), no una lista ni un numero.",op);
    }
}
static void farr_create(Value *dest, Value nv){ /* 90 vX tamano */
    long long n=dim_ll(nv,90,"el tamano del arreglo compacto",0,NUM_MAX_COMPACTO);
    farr_assign(dest, farr_alloc(n,"un arreglo compacto"), n);
}
static void farr_set(Value *a, Value idx, Value val){ /* 91 vX indice valor */
    farr_check(*a,91);
    long long i=dim_ll(idx,91,"el indice",LLONG_MIN/4,LLONG_MAX/4);
    if(i<0 || i>=a->flen){
        num_throwf("indice %lld fuera del arreglo compacto "
                       "(tiene %lld numeros, indices 0 a %lld) en el comando 91.",
                i, a->flen, a->flen-1);
    }
    a->fa[i]=(float)as_num(val);
}
static Value farr_get(Value a, Value idx){ /* 92 vX arreglo indice */
    farr_check(a,92);
    long long i=dim_ll(idx,92,"el indice",LLONG_MIN/4,LLONG_MAX/4);
    if(i<0 || i>=a.flen){
        num_throwf("indice %lld fuera del arreglo compacto "
                       "(tiene %lld numeros, indices 0 a %lld) en el comando 92.",
                i, a.flen, a.flen-1);
    }
    return num(a.fa[i]);
}
static unsigned long long farr_rng_state=0;
static float farr_rand01(void){ /* xorshift64*: rapido para millones de pesos */
    if(!farr_rng_state)
        farr_rng_state=((unsigned long long)time(NULL)+1)*0x9E3779B97F4A7C15ULL
                       ^ (unsigned long long)clock();
    unsigned long long x=farr_rng_state;
    x^=x>>12; x^=x<<25; x^=x>>27;
    farr_rng_state=x;
    return (float)(((x*0x2545F4914F6CDD1DULL)>>40) * (1.0/16777216.0));
}
static void farr_fill_random(Value *a, Value mnv, Value mxv){ /* 94 vX min max */
    farr_check(*a,94);
    float mn=(float)as_num(mnv), rango=(float)(as_num(mxv)-as_num(mnv));
    if(a->flen>2000000){
        /* cada hilo con su propio generador xorshift (semilla por hilo) */
        #pragma omp parallel
        {
            #ifdef _OPENMP
            int hilo=omp_get_thread_num();
            #else
            int hilo=0;
            #endif
            unsigned long long st=((unsigned long long)time(NULL)+1+hilo*7919)
                *0x9E3779B97F4A7C15ULL ^ (unsigned long long)clock()
                ^ ((unsigned long long)(hilo+1)*0x2545F4914F6CDD1DULL);
            if(!st) st=0x123456789ULL;
            #pragma omp for schedule(static)
            for(long long i=0;i<a->flen;i++){
                st^=st>>12; st^=st<<25; st^=st>>27;
                float u=(float)(((st*0x2545F4914F6CDD1DULL)>>40)*(1.0/16777216.0));
                a->fa[i]=mn+u*rango;
            }
        }
    } else {
        for(long long i=0;i<a->flen;i++) a->fa[i]=mn + farr_rand01()*rango;
    }
}
static void farr_fill(Value *a, Value val){ /* 99 vX valor */
    farr_check(*a,99);
    float x=(float)as_num(val);
    #pragma omp parallel for schedule(static) if(a->flen>2000000)
    for(long long i=0;i<a->flen;i++) a->fa[i]=x;
}
/* 95 vX matriz filas columnas vector
   matriz = arreglo compacto plano de filas*columnas (fila por fila),
   vector = arreglo compacto o lista de "columnas" numeros,
   resultado = arreglo compacto de "filas" numeros. */
static void farr_matvec(Value *dest, Value m, Value filasv, Value colsv, Value vec){
    farr_check(m,95);
    long long filas=dim_ll(filasv,95,"las filas",0,NUM_MAX_COMPACTO);
    long long cols=dim_ll(colsv,95,"las columnas",0,NUM_MAX_COMPACTO);
    long long total=prod_ll(filas,cols,95,"filas x columnas");
    if(m.flen != total){
        num_throwf("la matriz tiene %lld numeros pero %lld filas x %lld columnas "
                       "necesitan %lld (comando 95).",
                m.flen, filas, cols, total);
    }
    float *tmp=NULL; const float *v;
    if(vec.type==3){
        if(vec.flen != cols){
            num_throwf("el vector tiene %lld numeros pero la matriz tiene "
                           "%lld columnas (comando 95).", vec.flen, cols);
        }
        v=vec.fa;
    } else if(vec.type==2){
        if(list_len(vec) != cols){
            num_throwf("el vector (lista) tiene %d numeros pero la matriz tiene "
                           "%lld columnas (comando 95).", list_len(vec), cols);
        }
        tmp=farr_alloc(cols,"el vector");
        for(long long j=0;j<cols;j++) tmp[j]=(float)as_num(list_items(vec)[j]);
        v=tmp;
    } else {
        farr_die("el vector del comando 95 debe ser un arreglo compacto o una lista");
        v=NULL;
    }
    float *r=farr_alloc(filas,"el resultado de la matriz por vector");
    #pragma omp parallel for schedule(static) if(filas*cols>2000000)
    for(long long i=0;i<filas;i++){
        const float *fila=m.fa + i*cols;
        float s=0;
        for(long long j=0;j<cols;j++) s+=fila[j]*v[j];
        r[i]=s;
    }
    free(tmp);
    farr_assign(dest, r, filas);
}
static void farr_relu(Value *dest, Value a){ /* 96 vX arreglo */
    farr_check(a,96);
    if(dest->type==3 && dest->fa==a.fa){ /* 96 v1 v1: en el lugar, sin asignar */
        #pragma omp parallel for schedule(static) if(a.flen>2000000)
        for(long long i=0;i<a.flen;i++) if(a.fa[i]<0) a.fa[i]=0;
        return;
    }
    float *r=farr_alloc(a.flen,"el arreglo compacto");
    #pragma omp parallel for schedule(static) if(a.flen>2000000)
    for(long long i=0;i<a.flen;i++) r[i]=a.fa[i]>0 ? a.fa[i] : 0;
    farr_assign(dest, r, a.flen);
}
static Value farr_to_list(Value a){ /* 97 vX arreglo */
    farr_check(a,97);
    if(a.flen>2147483647LL)
        farr_die("ese arreglo compacto es demasiado grande para pasarlo a lista (comando 97); "
                 "las listas gastan mucha memoria, usa los comandos 90-99");
    Value r=lst_ll(a.flen); List *lr=list_ptr(r);
    for(long long i=0;i<a.flen;i++) lr->items[i]=num(a.fa[i]);
    return r;
}
static void farr_from_list(Value *dest, Value a){ /* 98 vX lista */
    if(a.type!=2) farr_die("el comando 98 necesita una lista para pasarla a arreglo compacto");
    List *la=list_ptr(a);
    float *r=farr_alloc(la->len,"el arreglo compacto");
    for(int i=0;i<la->len;i++) r[i]=(float)as_num(la->items[i]);
    farr_assign(dest, r, la->len);
}

/* ===== Texto y entrenamiento (100-109) =====
   100 normaliza texto (minusculas, sin acentos ni signos) y 101 busca una
   subcadena: con eso se sacan caracteristicas de frases para una red.
   102-105 son el paso de gradiente sobre arreglos compactos (backprop):
   actualizar pesos/sesgos y propagar el error hacia atras. 107/108 guardan
   y cargan un arreglo compacto en un archivo binario (pesos entrenados).
   109 busca una cuenta dentro de un texto y regresa sus pedazos. */
static Value txt_normalize(Value a){ /* 100 vX texto */
    char *s=as_str(a);
    char *r=xmalloc(strlen(s)+1);
    size_t o=0; int last_space=1; /* tambien recorta espacios al inicio */
    for(size_t i=0;s[i];i++){
        unsigned char c=(unsigned char)s[i];
        char out=0;
        if(c==0xC3 && s[i+1]){ /* letras acentuadas en UTF-8: a e i o u n u */
            unsigned char d=(unsigned char)s[i+1];
            if(d==0xA1||d==0x81) out='a';
            else if(d==0xA9||d==0x89) out='e';
            else if(d==0xAD||d==0x8D) out='i';
            else if(d==0xB3||d==0x93) out='o';
            else if(d==0xBA||d==0x9A||d==0xBC||d==0x9C) out='u';
            else if(d==0xB1||d==0x91) out='n';
            if(out) i++;
        }
        if(!out){
            if(c>='A'&&c<='Z') out=(char)(c-'A'+'a');
            else if((c>='a'&&c<='z')||(c>='0'&&c<='9')) out=(char)c;
            else out=' ';
        }
        if(out==' '){
            if(!last_space) r[o++]=' ';
            last_space=1;
        } else {
            r[o++]=out; last_space=0;
        }
    }
    if(o>0 && r[o-1]==' ') o--;
    r[o]=0; free(s);
    return txt_owned(r);
}
static Value txt_contains(Value a, Value b){ /* 101 vX texto subcadena */
    char *sa=as_str(a), *sb=as_str(b);
    int found = sb[0] && strstr(sa,sb)!=NULL;
    free(sa); free(sb);
    return num(found);
}
/* 109 vX texto: busca una cuenta dentro del texto ("33 x 1",
   "cuanto es 5 mas 3", "100 entre 4", "tres por cuatro") y regresa una
   lista [1, numero, "operador", numero, ...] con los pedazos en orden,
   o [0] si no hay cuenta. NO calcula: eso lo hace el programa con
   3/4/5/6, para que el resultado salga de las operaciones del lenguaje.
   Operadores: + - * / x y las palabras mas/menos/por/veces/entre/etc.
   Numeros: digitos con decimal (. o ,) y palabras cero..cien/mil
   (con "treinta y cinco"). Sin parentesis ni precedencia: el programa
   que reciba la lista decide el orden (lo natural: izquierda a derecha). */
typedef struct { int tipo; double num; char op; char palabra[32]; } Tok;
/* tipo: 0 numero, 1 operador, 2 palabra */
static int palabra_numero(const char *w, double *out){
    static const struct { const char *w; double n; } T[] = {
        {"cero",0},{"uno",1},{"una",1},{"un",1},{"dos",2},{"tres",3},
        {"cuatro",4},{"cinco",5},{"seis",6},{"siete",7},{"ocho",8},
        {"nueve",9},{"diez",10},{"once",11},{"doce",12},{"trece",13},
        {"catorce",14},{"quince",15},{"dieciseis",16},{"diecisiete",17},
        {"dieciocho",18},{"diecinueve",19},{"veinte",20},
        {"veintiuno",21},{"veintidos",22},{"veintitres",23},
        {"veinticuatro",24},{"veinticinco",25},{"veintiseis",26},
        {"veintisiete",27},{"veintiocho",28},{"veintinueve",29},
        {"treinta",30},{"cuarenta",40},{"cincuenta",50},{"sesenta",60},
        {"setenta",70},{"ochenta",80},{"noventa",90},
        {"cien",100},{"ciento",100},{"mil",1000},{NULL,0}};
    for(int i=0;T[i].w;i++) if(!strcmp(w,T[i].w)){ *out=T[i].n; return 1; }
    return 0;
}
static char palabra_operador(const char *w){
    if(!strcmp(w,"mas")||!strcmp(w,"suma")||!strcmp(w,"sumado")||
       !strcmp(w,"sumada")||!strcmp(w,"sumale")||!strcmp(w,"agrega"))
        return '+';
    if(!strcmp(w,"menos")||!strcmp(w,"resta")||!strcmp(w,"restado")||
       !strcmp(w,"restada")||!strcmp(w,"quitale"))
        return '-';
    if(!strcmp(w,"por")||!strcmp(w,"veces")||!strcmp(w,"multiplicado")||
       !strcmp(w,"multiplicada")||!strcmp(w,"multiplica")||
       !strcmp(w,"multiplicar"))
        return '*';
    if(!strcmp(w,"entre")||!strcmp(w,"dividido")||!strcmp(w,"dividida")||
       !strcmp(w,"divide")||!strcmp(w,"dividir")||!strcmp(w,"sobre"))
        return '/';
    return 0;
}
static Value txt_cuenta(Value a){ /* 109 vX texto */
    char *s=as_str(a);
    Tok *toks=NULL; int nt=0, capt=0;
    for(size_t i=0;s[i];){
        if(nt>=capt){ capt=capt?capt*2:256; toks=xrealloc(toks,sizeof(Tok)*(size_t)capt); }
        unsigned char c=(unsigned char)s[i];
        if(c>='0'&&c<='9'){
            char *fin=NULL;
            double val=strtod(s+i,&fin);
            /* strtod acepta exponente; la cuenta clasica no: si hay
               e/E pegado a digitos se deja como estaba (solo digitos) */
            i=(size_t)(fin-s);
            toks[nt].tipo=0; toks[nt].num=val; toks[nt].op=0;
            toks[nt].palabra[0]=0; nt++;
        } else if(c=='+'||c=='-'||c=='*'||c=='/'){
            toks[nt].tipo=1; toks[nt].op=(char)c; toks[nt].num=0;
            toks[nt].palabra[0]=0; nt++; i++;
        } else if(c==0xC3 && (unsigned char)s[i+1]==0x97){ /* × */
            toks[nt].tipo=1; toks[nt].op='*'; toks[nt].num=0;
            toks[nt].palabra[0]=0; nt++; i+=2;
        } else if(c==0xC3 && (unsigned char)s[i+1]==0xB7){ /* ÷ */
            toks[nt].tipo=1; toks[nt].op='/'; toks[nt].num=0;
            toks[nt].palabra[0]=0; nt++; i+=2;
        } else if(c==0xE2 && (unsigned char)s[i+1]==0x88 &&
                  (unsigned char)s[i+2]==0x92){ /* − */
            toks[nt].tipo=1; toks[nt].op='-'; toks[nt].num=0;
            toks[nt].palabra[0]=0; nt++; i+=3;
        } else if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c==0xC3){
            char buf[32]; int o=0;
            while(s[i]){
                unsigned char d=(unsigned char)s[i];
                char out=0;
                if(d==0xC3 && s[i+1]){
                    unsigned char e=(unsigned char)s[i+1];
                    if(e==0xA1||e==0x81) out='a';
                    else if(e==0xA9||e==0x89) out='e';
                    else if(e==0xAD||e==0x8D) out='i';
                    else if(e==0xB3||e==0x93) out='o';
                    else if(e==0xBA||e==0x9A||e==0xBC||e==0x9C) out='u';
                    else if(e==0xB1||e==0x91) out='n';
                    if(out) i++;
                }
                if(!out){
                    if(d>='A'&&d<='Z') out=(char)(d-'A'+'a');
                    else if(d>='a'&&d<='z') out=(char)d;
                    else break;
                }
                if(o<30) buf[o++]=out;
                i++;
            }
            buf[o]=0;
            if(o){
                double n;
                if(palabra_numero(buf,&n)){
                    toks[nt].tipo=0; toks[nt].num=n; toks[nt].op=0;
                    toks[nt].palabra[0]=0; nt++;
                } else {
                    toks[nt].tipo=2; toks[nt].num=0; toks[nt].op=0;
                    strcpy(toks[nt].palabra,buf); nt++;
                }
            }
        } else i++;
    }
    free(s);
    /* "treinta y cinco" -> un solo numero */
    for(int i=0;i+2<nt;i++){
        if(toks[i].tipo==0 && toks[i].num>=30 && toks[i].num<=90 &&
           (int)toks[i].num%10==0 && toks[i+1].tipo==2 &&
           !strcmp(toks[i+1].palabra,"y") && toks[i+2].tipo==0 &&
           toks[i+2].num>=1 && toks[i+2].num<=9){
            toks[i].num += toks[i+2].num;
            memmove(&toks[i+1],&toks[i+3],(nt-i-3)*sizeof(Tok));
            nt-=2;
        }
    }
    /* palabras-operador y la x entre numeros se vuelven operador */
    for(int i=0;i<nt;i++){
        if(toks[i].tipo==2){
            char op=palabra_operador(toks[i].palabra);
            if(!op && !strcmp(toks[i].palabra,"x") && i>0 && i+1<nt &&
               toks[i-1].tipo==0 &&
               (toks[i+1].tipo==0 ||
                (toks[i+1].tipo==1 && toks[i+1].op=='-')))
                op='*';
            if(op){ toks[i].tipo=1; toks[i].op=op; }
        }
    }
    /* buscar la secuencia numero (operador numero)+ mas larga */
    int mejor=-1, mejor_len=0;
    for(int i=0;i<nt;i++){
        int j=i;
        if(toks[j].tipo==1 && toks[j].op=='-' && j+1<nt &&
           toks[j+1].tipo==0) j++; /* signo menos inicial */
        if(toks[j].tipo!=0) continue;
        int k=j, pares=0;
        while(k+1<nt && toks[k+1].tipo==1){
            int m=k+2;
            if(m<nt && toks[m].tipo==1 && toks[m].op=='-') m++;
            if(m<nt && toks[m].tipo==0){ pares++; k=m; }
            else break;
        }
        if(pares>0 && (k-i+1)>mejor_len){ mejor=i; mejor_len=k-i+1; }
    }
    if(mejor<0){ Value r=lst(1); list_items(r)[0]=num(0); free(toks); return r; }
    Value r=lst(mejor_len+1);
    list_items(r)[0]=num(1);
    int o=1;
    for(int i=mejor;i<mejor+mejor_len;i++){
        if(toks[i].tipo==0) list_items(r)[o++]=num(toks[i].num);
        else { char b[2]={toks[i].op,0}; list_items(r)[o++]=txt(b); }
    }
    free(toks);
    return r;
}
/* Vector (compacto o lista) como float* de n numeros; *tmp hay que liberarlo. */
static const float *vec_ptr(Value v, long long n, int op, float **tmp){
    *tmp=NULL;
    if(v.type==3){
        if(v.flen!=n){
            num_throwf("el vector tiene %lld numeros pero se esperaban "
                           "%lld (comando %d).", v.flen, n, op);
        }
        return v.fa;
    }
    if(v.type==2){
        if(list_len(v)!=n){
            num_throwf("el vector (lista) tiene %d numeros pero se esperaban "
                           "%lld (comando %d).", list_len(v), n, op);
        }
        *tmp=farr_alloc(n,"el vector");
        for(long long j=0;j<n;j++) (*tmp)[j]=(float)as_num(list_items(v)[j]);
        return *tmp;
    }
    num_throwf("el comando %d necesita vectores (arreglo compacto o lista).",op);
    return NULL;
}
static void farr_check_mat(Value m, long long filas, long long cols, int op){
    farr_check(m,op);
    if(filas<0 || cols<0){
        num_throwf("filas y columnas no pueden ser negativas (comando %d).",op);
    }
    long long total=prod_ll(filas,cols,op,"filas x columnas");
    if(m.flen != total){
        num_throwf("la matriz tiene %lld numeros pero %lld filas x %lld columnas "
                       "necesitan %lld (comando %d).",
                m.flen, filas, cols, total, op);
    }
}
static long long dim_compacto(Value v,int op,const char *nombre){
    return dim_ll(v,op,nombre,0,NUM_MAX_COMPACTO);
}
/* 102 matriz filas columnas delta vector tasa
   Paso de gradiente: matriz[i][j] -= tasa * delta[i] * vector[j] */
static void farr_sgd_outer(Value *m, Value filasv, Value colsv,
                           Value delta, Value vec, Value tasav){
    long long filas=dim_compacto(filasv,102,"las filas"), cols=dim_compacto(colsv,102,"las columnas");
    farr_check_mat(*m,filas,cols,102);
    float *td=NULL,*tv=NULL;
    const float *d=vec_ptr(delta,filas,102,&td);
    const float *x=vec_ptr(vec,cols,102,&tv);
    float lr=(float)as_num(tasav);
    #pragma omp parallel for schedule(static) if(filas*cols>2000000)
    for(long long i=0;i<filas;i++){
        float paso=lr*d[i];
        float *fila=m->fa + i*cols;
        for(long long j=0;j<cols;j++) fila[j]-=paso*x[j];
    }
    free(td); free(tv);
}
/* 103 vX matriz filas columnas delta  ->  vX = matriz transpuesta x delta */
static void farr_matvec_t(Value *dest, Value m, Value filasv, Value colsv, Value delta){
    long long filas=dim_compacto(filasv,103,"las filas"), cols=dim_compacto(colsv,103,"las columnas");
    farr_check_mat(m,filas,cols,103);
    float *td=NULL;
    const float *d=vec_ptr(delta,filas,103,&td);
    float *r=farr_alloc(cols,"el resultado de la matriz transpuesta por vector");
    for(long long i=0;i<filas;i++){
        const float *fila=m.fa + i*cols;
        float di=d[i];
        for(long long j=0;j<cols;j++) r[j]+=fila[j]*di;
    }
    free(td);
    farr_assign(dest, r, cols);
}
static void farr_add_inplace(Value *a, Value b){ /* 104 vX otro: vX += otro */
    farr_check(*a,104);
    float *tb=NULL;
    const float *x=vec_ptr(b,a->flen,104,&tb);
    #pragma omp parallel for schedule(static) if(a->flen>2000000)
    for(long long i=0;i<a->flen;i++) a->fa[i]+=x[i];
    free(tb);
}
static void farr_sgd_bias(Value *b, Value delta, Value tasav){ /* 105 sesgos delta tasa */
    farr_check(*b,105);
    float *td=NULL;
    const float *d=vec_ptr(delta,b->flen,105,&td);
    float lr=(float)as_num(tasav);
    for(long long i=0;i<b->flen;i++) b->fa[i]-=lr*d[i];
    free(td);
}
/* 106 vX "1.5,-0.3,2"  ->  arreglo compacto desde texto con numeros
   separados por comas. Sirve para incrustar pesos entrenados en el programa
   sin miles de lineas 91 (que hacen lentisima la compilacion). */
static void farr_from_text(Value *dest, Value a){
    char *s=as_str(a);
    long long n=0;
    if(s[0]){ n=1; for(char *p=s;*p;p++) if(*p==',') n++; }
    float *r=farr_alloc(n,"el arreglo compacto");
    char *p=s;
    for(long long i=0;i<n;i++){
        char *end=NULL;
        r[i]=(float)strtod(p,&end);
        if(end==p){
            char buf[128];
            snprintf(buf,sizeof buf,"el texto del comando 106 tiene algo que no es "
                     "un numero cerca de: %.20s",p);
            free(r); free(s); num_throw(buf);
        }
        p=end;
        if(*p==',') p++;
    }
    free(s);
    farr_assign(dest, r, n);
}
static void farr_save(Value a, Value name){ /* 107 arreglo "archivo" */
    farr_check(a,107);
    char *fn=as_str(name);
    FILE *f=fopen(fn,"wb");
    if(!f){
        num_throwf("no se pudo guardar el arreglo en %s (comando 107).",fn);
    }
    long long n=a.flen;
    int ok=fwrite("NUMF",1,4,f)==4 && fwrite(&n,sizeof n,1,f)==1 &&
           (n==0 || fwrite(a.fa,sizeof(float),(size_t)n,f)==(size_t)n);
    if(fclose(f)!=0) ok=0;
    if(!ok) num_throwf("no se pudo terminar de guardar el arreglo en %s (comando 107).",fn);
    free(fn);
}
static void farr_load(Value *dest, Value name){ /* 108 vX "archivo" */
    char *fn=as_str(name);
    FILE *f=fopen(fn,"rb");
    if(!f){
        num_throwf("no se pudo abrir %s para cargar el arreglo (comando 108).",fn);
    }
    char magic[4]; long long n=-1;
    if(fread(magic,1,4,f)!=4 || memcmp(magic,"NUMF",4)!=0 ||
       fread(&n,sizeof n,1,f)!=1 || n<0){
        fclose(f);
        num_throwf("%s no es un arreglo guardado con el comando 107.",fn);
    }
    struct stat st;
    if(fstat(fileno(f),&st)!=0 || st.st_size!=4+(off_t)sizeof n+(off_t)n*(off_t)sizeof(float)){
        fclose(f);
        num_throwf("%s esta incompleto o alterado (comando 108).",fn);
    }
    float *r=farr_alloc(n,"el arreglo cargado");
    if(n>0 && fread(r,sizeof(float),(size_t)n,f)!=(size_t)n){
        free(r); fclose(f);
        num_throwf("%s esta incompleto (comando 108).",fn);
    }
    fclose(f); free(fn);
    farr_assign(dest, r, n);
}

/* ===== Archivos, red y entrenamiento grande (110-118) =====
   110 leer archivo de texto, 111 escribir archivo de texto,
   112 existe archivo, 113 descargar URL (GET http/https),
   114/115 paso Adam (matriz/sesgos), 116 mascara ReLU del delta,
   117 liberar memoria de una variable, 118 pedazo de arreglo compacto. */
static Value file_read(Value name){ /* 110 vX "archivo" */
    char *fn=as_str(name);
    FILE *f=fopen(fn,"rb");
    if(!f){
        num_throwf("no se pudo abrir el archivo %s para leerlo "
                       "(comando 110). Revisa que exista y la ruta este bien.",fn);
    }
    size_t cap=65536, len=0;
    char *buf=xmalloc(cap+1);
    size_t got;
    while((got=fread(buf+len,1,cap-len,f))>0){
        len+=got;
        if(len==cap){
            if(cap>SIZE_MAX/2){ fclose(f); free(buf);
                num_throwf("el archivo %s no cabe en la memoria (comando 110).",fn); }
            cap*=2; buf=xrealloc(buf,cap+1);
        }
    }
    if(ferror(f)){
        fclose(f); free(buf);
        num_throwf("no se pudo terminar de leer el archivo %s (comando 110).",fn);
    }
    fclose(f); free(fn);
    buf[len]=0;
    return txt_owned(buf);
}
static void file_write(Value name, Value contenido){ /* 111 "archivo" texto */
    char *fn=as_str(name);
    char *txto=as_str(contenido);
    FILE *f=fopen(fn,"wb");
    if(!f){
        num_throwf("no se pudo crear/escribir el archivo %s "
                       "(comando 111). Revisa la ruta y los permisos.",fn);
    }
    size_t n=strlen(txto);
    int ok=fwrite(txto,1,n,f)==n;
    if(fclose(f)!=0) ok=0;
    if(!ok) num_throwf("no se pudo terminar de escribir el archivo %s (comando 111).",fn);
    free(fn); free(txto);
}
static Value file_exists(Value name){ /* 112 vX "archivo" */
    char *fn=as_str(name);
    struct stat st;
    int ok=stat(fn,&st)==0;
    free(fn);
    return num(ok);
}
#ifdef NUM_RED

static char *b64_encode(const char *in){
    static const char *T="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    size_t n=strlen(in);
    char *out=xmalloc(4*((n+2)/3)+1); size_t o=0;
    for(size_t i=0;i<n;i+=3){
        int rem=n-i; if(rem>3)rem=3;
        unsigned v=(unsigned char)in[i]<<16;
        if(rem>1)v|=(unsigned char)in[i+1]<<8;
        if(rem>2)v|=(unsigned char)in[i+2];
        out[o++]=T[(v>>18)&63]; out[o++]=T[(v>>12)&63];
        out[o++]=rem>1?T[(v>>6)&63]:'=';
        out[o++]=rem>2?T[v&63]:'=';
    }
    out[o]=0; return out;
}
/* Si el entorno define http_proxy/https_proxy, se usa ese proxy
   (tunel CONNECT para https). Regresa 1 si hay proxy. */
static int proxy_info(int https, const char *host, char *phost, size_t phcap, int *pport, char **auth){
    const char *np=getenv("no_proxy");
    if(!np||!*np) np=getenv("NO_PROXY");
    if(np&&host){
        size_t hl=strlen(host);
        for(const char *q=np;*q;){
            while(*q==' '||*q==',') q++;
            const char *fin=strchr(q,',');
            size_t n=fin?(size_t)(fin-q):strlen(q);
            while(n>0&&(q[n-1]==' ')) n--;
            if(n==hl&&!strncasecmp(q,host,n)) return 0;
            if(n>1&&q[0]=='.'&&hl>=n-1&&!strcasecmp(host+hl-(n-1),q+1)) return 0;
            if(!fin) break;
            q=fin+1;
        }
    }
    const char *p=getenv(https?"https_proxy":"http_proxy");
    if(!p||!*p) p=getenv(https?"HTTPS_PROXY":"HTTP_PROXY");
    if(!p||!*p) return 0;
    const char *r=p;
    if(!strncmp(r,"http://",7)) r+=7;
    else if(!strncmp(r,"https://",8)) r+=8;
    const char *slash=strchr(r,'/');
    size_t len=slash?(size_t)(slash-r):strlen(r);
    char buf[1024];
    if(len>=sizeof buf) return 0;
    memcpy(buf,r,len); buf[len]=0;
    char *at=strrchr(buf,'@');
    *auth=NULL;
    char *hp=buf;
    if(at){ *at=0; *auth=b64_encode(buf); hp=at+1; }
    char *colon=strrchr(hp,':');
    *pport=3128;
    if(colon){ *pport=atoi(colon+1); *colon=0; }
    if(strlen(hp)>=phcap){ free(*auth); return 0; }
    strcpy(phost,hp);
    return 1;
}
static int conectar_a(const char *host, int puerto){
    struct addrinfo hints,*res=NULL;
    memset(&hints,0,sizeof hints);
    hints.ai_family=AF_UNSPEC; hints.ai_socktype=SOCK_STREAM;
    char ps[16]; snprintf(ps,sizeof ps,"%d",puerto);
    if(getaddrinfo(host,ps,&hints,&res)!=0) return -2;
    int sock=-1;
    for(struct addrinfo *ai=res;ai;ai=ai->ai_next){
        sock=socket(ai->ai_family,ai->ai_socktype,ai->ai_protocol);
        if(sock<0) continue;
        if(connect(sock,ai->ai_addr,ai->ai_addrlen)==0) break;
        close(sock); sock=-1;
    }
    freeaddrinfo(res);
    return sock;
}
static void red_die(const char *que, const char *url){
    num_throwf("red (comando 113): %s (URL: %s)",que,url);
}
/* Descarga GET http/https sin tope de tamano (el limite es la RAM),
   sigue redirecciones y verifica el certificado en https. El unico
   freno es contra ciclos de redirecciones infinitos. Nunca ejecuta
   lo descargado: regresa el contenido como texto. */
static Value net_get(Value urlv){ /* 113 vX "https://..." */
    char *url0=as_str(urlv);
    char *url=xstrdup(url0);
    for(int salto=0; salto<=100; salto++){
        int https=0; const char *resto=NULL;
        if(!strncmp(url,"https://",8)){ https=1; resto=url+8; }
        else if(!strncmp(url,"http://",7)){ resto=url+7; }
        else red_die("la URL debe empezar con http:// o https://",url0);
        int puerto=https?443:80;
        const char *slash=strchr(resto,'/');
        size_t hlen=slash?(size_t)(slash-resto):strlen(resto);
        if(hlen==0) red_die("la URL no tiene un servidor valido",url0);
        char *host=xmalloc(hlen+1);
        memcpy(host,resto,hlen); host[hlen]=0;
        char *colon=strrchr(host,':');
        if(colon){ puerto=atoi(colon+1); *colon=0; if(puerto<=0) red_die("puerto no valido en la URL",url0); }
        const char *ruta=slash?slash:"/";
        char phost[512]; int pport=0; char *pauth=NULL;
        int usa_proxy=proxy_info(https,host,phost,sizeof phost,&pport,&pauth);
        int sock = usa_proxy ? conectar_a(phost,pport) : conectar_a(host,puerto);
        if(sock==-2){ free(pauth); red_die("no se encontro el servidor (revisa la URL o tu conexion a internet)",url0); }
        if(sock<0){ free(pauth); red_die("no se pudo conectar con el servidor (sin internet o servidor caido)",url0); }
        if(usa_proxy && https){
            char *creq=xmalloc(strlen(host)+strlen(pauth?pauth:"")+256);
            sprintf(creq,"CONNECT %s:%d HTTP/1.1\r\nHost: %s:%d\r\n%s%s%s\r\n",
                    host,puerto,host,puerto,
                    pauth?"Proxy-Authorization: Basic ":"",pauth?pauth:"",
                    pauth?"\r\n":"");
            send(sock,creq,strlen(creq),0); free(creq);
            char resp[4096]={0}; size_t rl=0;
            while(rl<sizeof resp-1 && !strstr(resp,"\r\n\r\n")){
                int g=recv(sock,resp+rl,sizeof resp-1-rl,0);
                if(g<=0) break;
                rl+=(size_t)g; resp[rl]=0;
            }
            int pcod=0; sscanf(resp,"HTTP/%*s %d",&pcod);
            if(pcod!=200){ close(sock); free(pauth);
                red_die("el proxy no dejo abrir la conexion segura",url0); }
        }
        SSL_CTX *ctx=NULL; SSL *ssl=NULL;
        if(https){
            ctx=SSL_CTX_new(TLS_client_method());
            if(!ctx){ close(sock); red_die("no se pudo iniciar la conexion segura (https)",url0); }
            SSL_CTX_set_default_verify_paths(ctx);
            ssl=SSL_new(ctx);
            SSL_set_fd(ssl,sock);
            SSL_set_tlsext_host_name(ssl,host);
            SSL_set1_host(ssl,host);
            SSL_set_verify(ssl,SSL_VERIFY_PEER,NULL);
            if(SSL_connect(ssl)!=1){
                SSL_free(ssl); SSL_CTX_free(ctx); close(sock);
                red_die("fallo la conexion segura https (certificado o servidor)",url0);
            }
        }
        char *req=xmalloc(strlen(url)+strlen(host)+strlen(pauth?pauth:"")+512);
        if(usa_proxy && !https)
            sprintf(req,"GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: NUM/1.0\r\n"
                        "%s%s%sAccept: */*\r\nConnection: close\r\n\r\n",
                    url,host,pauth?"Proxy-Authorization: Basic ":"",
                    pauth?pauth:"",pauth?"\r\n":"");
        else
            sprintf(req,"GET %s HTTP/1.1\r\nHost: %s\r\nUser-Agent: NUM/1.0\r\n"
                        "Accept: */*\r\nConnection: close\r\n\r\n",ruta,host);
        free(pauth);
        int enviado = ssl ? SSL_write(ssl,req,strlen(req))
                          : (int)send(sock,req,strlen(req),0);
        free(req);
        if(enviado<=0){
            if(ssl){ SSL_free(ssl); SSL_CTX_free(ctx); }
            close(sock); red_die("no se pudo enviar la peticion al servidor",url0);
        }
        size_t cap=65536,len=0;
        char *buf=xmalloc(cap+1);
        for(;;){
            if(len==cap){
                if(cap>SIZE_MAX/2){
                    if(ssl){ SSL_free(ssl); SSL_CTX_free(ctx); }
                    close(sock);
                    red_die("la descarga no cabe en la memoria",url0);
                }
                cap*=2; buf=xrealloc(buf,cap+1);
            }
            int got = ssl ? SSL_read(ssl,buf+len,cap-len)
                          : (int)recv(sock,buf+len,cap-len,0);
            if(got<0){
                if(ssl){ SSL_free(ssl); SSL_CTX_free(ctx); }
                close(sock); free(buf);
                red_die("se corto la descarga (red inestable o servidor caido)",url0);
            }
            if(got==0) break;
            len+=(size_t)got;
        }
        if(ssl){ SSL_free(ssl); SSL_CTX_free(ctx); }
        close(sock);
        buf[len]=0;
        /* separar encabezados del cuerpo */
        char *cuerpo=strstr(buf,"\r\n\r\n");
        int salto_hdr=4;
        if(!cuerpo){ cuerpo=strstr(buf,"\n\n"); salto_hdr=2; }
        if(!cuerpo){ free(buf); red_die("el servidor respondio algo que no es HTTP",url0); }
        int codigo=0;
        sscanf(buf,"HTTP/%*s %d",&codigo);
        if(codigo>=300&&codigo<400){
            char *loc=strcasestr(buf,"\nLocation:");
            if(loc && loc<cuerpo){
                loc+=10; while(*loc==' '||*loc=='\t') loc++;
                char *fin=strpbrk(loc,"\r\n");
                size_t ll=fin?(size_t)(fin-loc):strlen(loc);
                char *nueva=xmalloc(ll+strlen(host)+16);
                if(ll>0&&loc[0]=='/') sprintf(nueva,"%s://%s%.*s",https?"https":"http",host,(int)ll,loc);
                else sprintf(nueva,"%.*s",(int)ll,loc);
                free(buf); free(url); free(host); url=nueva;
                continue;
            }
            free(buf); red_die("el servidor redirige pero no dice a donde",url0);
        }
        if(codigo<200||codigo>=300){
            char msg[128];
            snprintf(msg,sizeof msg,"el servidor respondio con error HTTP %d",codigo);
            free(buf); red_die(msg,url0);
        }
        cuerpo+=salto_hdr;
        size_t clen=len-(size_t)(cuerpo-buf);
        /* cuerpo en pedazos (chunked): juntarlos */
        char *te=strcasestr(buf,"\nTransfer-Encoding:");
        if(te && te<cuerpo && strcasestr(te,"chunked") && strcasestr(te,"chunked")<cuerpo){
            char *salida=xmalloc(clen+1); size_t olen=0;
            char *p=cuerpo,*fin=buf+len;
            while(p<fin){
                char *eol=strstr(p,"\r\n");
                if(!eol||eol>=fin) break;
                char *endnum=NULL;
                long n=strtol(p,&endnum,16);
                if(endnum==p||n<0) break;
                if(n==0) break;
                p=eol+2;
                if(p>fin||n>fin-p) n=fin-p;
                if(n<0) break;
                memcpy(salida+olen,p,(size_t)n); olen+=(size_t)n;
                p+=n;
                if(fin-p>=2&&p[0]=='\r'&&p[1]=='\n') p+=2;
                else break;
            }
            salida[olen]=0;
            free(buf); free(url); free(url0); free(host);
            return txt_owned(salida);
        }
        char *salida=xmalloc(clen+1);
        memcpy(salida,cuerpo,clen); salida[clen]=0;
        free(buf); free(url); free(url0); free(host);
        return txt_owned(salida);
    }
    red_die("demasiadas redirecciones (mas de 100: posible ciclo)",url0);
    return num(0);
}
#else
static Value net_get(Value urlv){
    (void)urlv;
    num_throwf("este programa se compilo sin red (comando 113).");
    return num(0);
}
#endif
/* 114 matriz filas columnas delta vector tasa m v paso
   Paso Adam sobre la matriz plana: m y v son arreglos compactos del mismo
   tamano que la matriz (momentos, empiezan en ceros con 90), paso es el
   numero de paso empezando en 1. Gradiente = delta[i]*vector[j]. */
static void farr_adam_outer(Value *m, Value filasv, Value colsv,
                            Value delta, Value vec, Value tasav,
                            Value *mm, Value *vv, Value pasov){
    long long filas=dim_compacto(filasv,114,"las filas"), cols=dim_compacto(colsv,114,"las columnas");
    farr_check_mat(*m,filas,cols,114);
    farr_check(*mm,114); farr_check(*vv,114);
    if(mm->flen!=m->flen||vv->flen!=m->flen){
        num_throwf("los momentos m y v del comando 114 deben tener "
                       "el mismo tamano que la matriz (%lld numeros).",m->flen);
    }
    float *td=NULL,*tv=NULL;
    const float *d=vec_ptr(delta,filas,114,&td);
    const float *x=vec_ptr(vec,cols,114,&tv);
    double lr=as_num(tasav), t=as_num(pasov);
    if(t<1) t=1;
    double bc1=1.0-pow(0.9,t), bc2=1.0-pow(0.999,t);
    #pragma omp parallel for schedule(static) if(filas*cols>2000000)
    for(long long i=0;i<filas;i++){
        float *fila=m->fa+i*cols, *fm=mm->fa+i*cols, *fv=vv->fa+i*cols;
        for(long long j=0;j<cols;j++){
            double g=(double)d[i]*x[j];
            fm[j]=(float)(0.9*fm[j]+0.1*g);
            fv[j]=(float)(0.999*fv[j]+0.001*g*g);
            fila[j]-=(float)(lr*(fm[j]/bc1)/(sqrt(fv[j]/bc2)+1e-8));
        }
    }
    free(td); free(tv);
}
/* 115 sesgos delta tasa m v paso: paso Adam sobre sesgos */
static void farr_adam_bias(Value *b, Value delta, Value tasav,
                           Value *mm, Value *vv, Value pasov){
    farr_check(*b,115); farr_check(*mm,115); farr_check(*vv,115);
    if(mm->flen!=b->flen||vv->flen!=b->flen){
        num_throwf("los momentos m y v del comando 115 deben tener "
                       "el mismo tamano que los sesgos (%lld numeros).",b->flen);
    }
    float *td=NULL;
    const float *d=vec_ptr(delta,b->flen,115,&td);
    double lr=as_num(tasav), t=as_num(pasov);
    if(t<1) t=1;
    double bc1=1.0-pow(0.9,t), bc2=1.0-pow(0.999,t);
    for(long long i=0;i<b->flen;i++){
        double g=d[i];
        mm->fa[i]=(float)(0.9*mm->fa[i]+0.1*g);
        vv->fa[i]=(float)(0.999*vv->fa[i]+0.001*g*g);
        b->fa[i]-=(float)(lr*(mm->fa[i]/bc1)/(sqrt(vv->fa[i]/bc2)+1e-8));
    }
    free(td);
}
/* 116 delta activaciones: mascara ReLU en el lugar
   (donde la activacion fue 0, el delta se vuelve 0) */
static void farr_relu_mask(Value *delta, Value act){
    farr_check(*delta,116);
    float *ta=NULL;
    const float *a=vec_ptr(act,delta->flen,116,&ta);
    #pragma omp parallel for schedule(static) if(delta->flen>2000000)
    for(long long i=0;i<delta->flen;i++) if(a[i]<=0) delta->fa[i]=0;
    free(ta);
}
/* 117 vX: soltar la referencia de la variable y dejarla en 0.
   Si otra variable comparte el valor, sigue valido para ella:
   la memoria se libera solo cuando ya nadie lo usa. */
static void val_free(Value *v){
    Value viejo=*v;
    *v=num(0);
    val_release(viejo);
}
/* 197 vX: borrar seguro el contenido (claves, textos, arreglos) y
   soltar la variable. Si otra variable comparte el mismo valor,
   tambien vera el contenido borrado. */
static void val_wipe_free(Value *v){
    val_wipe_depth(*v,0);
    val_free(v);
}
/* 118 vX arreglo desde tamano: copia un pedazo del arreglo compacto
   (ej. sacar una fila de un dataset guardado plano) */
static void farr_slice(Value *dest, Value a, Value desdev, Value tamv){
    farr_check(a,118);
    long long desde=dim_ll(desdev,118,"el inicio del pedazo",LLONG_MIN/4,LLONG_MAX/4);
    long long tam=dim_ll(tamv,118,"el tamano del pedazo",LLONG_MIN/4,LLONG_MAX/4);
    if(desde<0||tam<0||desde>a.flen||tam>a.flen-desde){
        num_throwf("pedazo fuera del arreglo compacto (desde %lld, "
                       "tamano %lld, el arreglo tiene %lld numeros) en el comando 118.",
                desde,tam,a.flen);
    }
    float *r=farr_alloc(tam,"el pedazo de arreglo");
    memcpy(r,a.fa+desde,(size_t)tam*sizeof(float));
    farr_assign(dest,r,tam);
}


/* ===== Superpoderes (160-185) =====
   160-167 graficos de un golpe, 170-175 IA/datos, 180-185 simulacion.
   Todos los errores se lanzan con num_throw: atrapables con 140/141. */

/* --- Graficos super (160-167) --- */
static void gfx_require(int op){
    if(!gfx_px || gfx_w<1 || gfx_h<1)
        num_throwf("el comando %d necesita un lienzo: crea uno primero con 60 ancho alto.",op);
}
static void gfx_set_px(int x,int y,int r,int g,int b){
    size_t i=((size_t)y*gfx_w+x)*3;
    gfx_px[i]=(unsigned char)(r<0?0:r>255?255:r);
    gfx_px[i+1]=(unsigned char)(g<0?0:g>255?255:g);
    gfx_px[i+2]=(unsigned char)(b<0?0:b>255?255:b);
}
static void gfx_paleta(double t,int paleta,int *r,int *g,int *b){
    /* t: 0..1 (0 = dentro del conjunto = negro) */
    if(t<=0){ *r=*g=*b=0; return; }
    if(t>1)t=1;
    double x=t;
    switch(paleta){
    case 1: /* oceano: azul profundo -> turquesa -> blanco */
        *r=(int)(255*x*x); *g=(int)(200*x); *b=(int)(80+175*x); break;
    case 2: /* arcoiris */
        *r=(int)(255*fabs(sin(3.14159265*x)));
        *g=(int)(255*fabs(sin(3.14159265*(x+0.333))));
        *b=(int)(255*fabs(sin(3.14159265*(x+0.666)))); break;
    case 3: /* gris */
        *r=*g=*b=(int)(255*x); break;
    default: /* 0 fuego: negro -> rojo -> naranja -> amarillo -> blanco */
        *r=(int)(255*fmin(1,x*3));
        *g=(int)(255*fmax(0,fmin(1,x*3-1)));
        *b=(int)(255*fmax(0,x*3-2)); break;
    }
}
static void gfx_fractal(Value iterv, Value paletav, int es_julia,
                        double cre, double cim){ /* 160 Mandelbrot, 161 Julia */
    int op=es_julia?161:160;
    gfx_require(op);
    long long iterll=dim_ll(iterv,op,"las iteraciones del fractal",1,2147483647LL);
    int iter=(int)iterll, paleta=(int)as_num(paletav);
    if(paleta<0||paleta>3)
        num_throwf("la paleta del fractal debe ser 0 fuego, 1 oceano, 2 arcoiris o 3 gris (comando %d).",op);
    double x0,x1;
    if(es_julia){ x0=-1.6; x1=1.6; } else { x0=-2.5; x1=1.0; }
    double yspan=(x1-x0)*gfx_h/gfx_w;
    double y0=-yspan/2, y1=yspan/2;
    #pragma omp parallel for schedule(dynamic,16) if((long long)gfx_w*gfx_h>200000)
    for(int py=0;py<gfx_h;py++){
        for(int px=0;px<gfx_w;px++){
            double zx,zy,cx,cy;
            double mx=x0+(x1-x0)*px/(gfx_w>1?gfx_w-1:1);
            double my=y0+(y1-y0)*py/(gfx_h>1?gfx_h-1:1);
            if(es_julia){ zx=mx; zy=my; cx=cre; cy=cim; }
            else { zx=0; zy=0; cx=mx; cy=my; }
            int i=0;
            while(zx*zx+zy*zy<=4.0 && i<iter){
                double t=zx*zx-zy*zy+cx;
                zy=2*zx*zy+cy; zx=t; i++;
            }
            int r,g,b;
            if(i>=iter) gfx_paleta(0,paleta,&r,&g,&b);
            else gfx_paleta(sqrt((double)i/iter),paleta,&r,&g,&b);
            gfx_set_px(px,py,r,g,b);
        }
    }
}
static void gfx_flood(Value xv, Value yv){ /* 162 x y */
    gfx_require(162);
    long long xl=dim_ll(xv,162,"la x del relleno",LLONG_MIN/4,LLONG_MAX/4);
    long long yl=dim_ll(yv,162,"la y del relleno",LLONG_MIN/4,LLONG_MAX/4);
    if(xl<0||yl<0||xl>=gfx_w||yl>=gfx_h)
        num_throwf("el punto (%lld,%lld) esta fuera del lienzo de %dx%d (comando 162).",
                   xl,yl,gfx_w,gfx_h);
    int x=(int)xl, y=(int)yl;
    size_t i0=((size_t)y*gfx_w+x)*3;
    unsigned char tr=gfx_px[i0],tg=gfx_px[i0+1],tb=gfx_px[i0+2];
    if(tr==gfx_r&&tg==gfx_g&&tb==gfx_b) return;
    long long total=(long long)gfx_w*gfx_h;
    int *pila=xmalloc(sizeof(int)*2*(size_t)total);
    unsigned char *visto=xcalloc((size_t)total,1);
    long long sp=0;
    pila[sp++]=x; pila[sp++]=y; visto[(size_t)y*gfx_w+x]=1;
    const int dxs[4]={1,-1,0,0}, dys[4]={0,0,1,-1};
    while(sp>0){
        int cy=pila[--sp], cx=pila[--sp];
        size_t i=((size_t)cy*gfx_w+cx)*3;
        gfx_px[i]=gfx_r; gfx_px[i+1]=gfx_g; gfx_px[i+2]=gfx_b;
        for(int k=0;k<4;k++){
            int nx=cx+dxs[k], ny=cy+dys[k];
            if(nx<0||ny<0||nx>=gfx_w||ny>=gfx_h) continue;
            size_t ni=((size_t)ny*gfx_w+nx)*3;
            if(visto[(size_t)ny*gfx_w+nx]) continue;
            if(gfx_px[ni]!=tr||gfx_px[ni+1]!=tg||gfx_px[ni+2]!=tb) continue;
            visto[(size_t)ny*gfx_w+nx]=1;
            pila[sp++]=nx; pila[sp++]=ny;
        }
    }
    free(visto); free(pila);
}
static void gfx_grad_lineal(Value *a){ /* 163 x1 y1 x2 y2 r1 g1 b1 r2 g2 b2 */
    gfx_require(163);
    double x1=as_num(a[0]),y1=as_num(a[1]),x2=as_num(a[2]),y2=as_num(a[3]);
    double dx=x2-x1, dy=y2-y1, den=dx*dx+dy*dy;
    if(den==0) num_throw("el degradado lineal necesita dos puntos distintos (comando 163).");
    #pragma omp parallel for schedule(static) if((long long)gfx_w*gfx_h>200000)
    for(int y=0;y<gfx_h;y++) for(int x=0;x<gfx_w;x++){
        double t=((x-x1)*dx+(y-y1)*dy)/den;
        if(t<0)t=0; if(t>1)t=1;
        gfx_set_px(x,y,
            (int)(as_num(a[4])+(as_num(a[7])-as_num(a[4]))*t),
            (int)(as_num(a[5])+(as_num(a[8])-as_num(a[5]))*t),
            (int)(as_num(a[6])+(as_num(a[9])-as_num(a[6]))*t));
    }
}
static void gfx_grad_radial(Value *a){ /* 164 cx cy radio r1 g1 b1 r2 g2 b2 */
    gfx_require(164);
    double cx=as_num(a[0]),cy=as_num(a[1]),radio=as_num(a[2]);
    if(radio<=0) num_throw("el radio del degradado radial debe ser mayor que cero (comando 164).");
    #pragma omp parallel for schedule(static) if((long long)gfx_w*gfx_h>200000)
    for(int y=0;y<gfx_h;y++) for(int x=0;x<gfx_w;x++){
        double t=sqrt((x-cx)*(x-cx)+(y-cy)*(y-cy))/radio;
        if(t>1)t=1;
        gfx_set_px(x,y,
            (int)(as_num(a[3])+(as_num(a[6])-as_num(a[3]))*t),
            (int)(as_num(a[4])+(as_num(a[7])-as_num(a[4]))*t),
            (int)(as_num(a[5])+(as_num(a[8])-as_num(a[5]))*t));
    }
}
static void gfx_voltear(Value modov){ /* 165 modo: 0 horizontal, 1 vertical, 2 ambos */
    gfx_require(165);
    int modo=(int)as_num(modov);
    if(modo<0||modo>2)
        num_throw("el modo de voltear debe ser 0 horizontal, 1 vertical o 2 ambos (comando 165).");
    unsigned char *nuevo=xmalloc((size_t)gfx_w*gfx_h*3);
    if(!nuevo) num_throw("sin memoria para voltear el lienzo (comando 165).");
    for(int y=0;y<gfx_h;y++) for(int x=0;x<gfx_w;x++){
        int sx=(modo==0||modo==2)?gfx_w-1-x:x;
        int sy=(modo==1||modo==2)?gfx_h-1-y:y;
        memcpy(nuevo+((size_t)y*gfx_w+x)*3, gfx_px+((size_t)sy*gfx_w+sx)*3, 3);
    }
    free(gfx_px); gfx_px=nuevo;
}
static void gfx_rotar(Value sentidov){ /* 166 sentido: 1 horario, -1 antihorario */
    gfx_require(166);
    int sentido=(int)as_num(sentidov);
    if(sentido!=1&&sentido!=-1)
        num_throw("el sentido de rotar debe ser 1 (horario) o -1 (antihorario) (comando 166).");
    int nw=gfx_h, nh=gfx_w;
    unsigned char *nuevo=xmalloc((size_t)nw*nh*3);
    if(!nuevo) num_throw("sin memoria para rotar el lienzo (comando 166).");
    for(int y=0;y<gfx_h;y++) for(int x=0;x<gfx_w;x++){
        int nx = sentido==1 ? gfx_h-1-y : y;
        int ny = sentido==1 ? x : gfx_w-1-x;
        memcpy(nuevo+((size_t)ny*nw+nx)*3, gfx_px+((size_t)y*gfx_w+x)*3, 3);
    }
    free(gfx_px); gfx_px=nuevo; gfx_w=nw; gfx_h=nh;
}
static void gfx_desenfoque(Value radiov){ /* 167 radio: desenfoque de caja */
    gfx_require(167);
    long long radioll=dim_ll(radiov,167,"el radio del desenfoque",1,2147483647LL);
    long long radio=radioll;
    long long maxr=gfx_w>gfx_h?gfx_w:gfx_h;
    if(radio>maxr) radio=maxr; /* mas grande que el lienzo = mismo resultado */
    size_t total=(size_t)gfx_w*(size_t)gfx_h;
    unsigned char *tmp=xmalloc(total*3);
    unsigned char *nuevo=xmalloc(total*3);
    /* separable: primero horizontal, luego vertical, con ventana
       deslizante: el costo no crece con el radio */
    #pragma omp parallel for schedule(static) if(total>200000)
    for(int y=0;y<gfx_h;y++){
        long long sr=0,sg=0,sb=0;
        for(long long x=0;x<gfx_w+radio;x++){
            if(x<gfx_w){
                size_t i=((size_t)y*gfx_w+x)*3;
                sr+=gfx_px[i]; sg+=gfx_px[i+1]; sb+=gfx_px[i+2];
            }
            long long fuera=x-2*radio-1;
            if(fuera>=0){
                size_t i=((size_t)y*gfx_w+fuera)*3;
                sr-=gfx_px[i]; sg-=gfx_px[i+1]; sb-=gfx_px[i+2];
            }
            long long cx=x-radio;
            if(cx>=0&&cx<gfx_w){
                long long x0=cx-radio<0?0:cx-radio;
                long long x1=cx+radio>=gfx_w?gfx_w-1:cx+radio;
                long long n=x1-x0+1;
                size_t i=((size_t)y*gfx_w+cx)*3;
                tmp[i]=(unsigned char)(sr/n); tmp[i+1]=(unsigned char)(sg/n);
                tmp[i+2]=(unsigned char)(sb/n);
            }
        }
    }
    #pragma omp parallel for schedule(static) if(total>200000)
    for(int x=0;x<gfx_w;x++){
        long long sr=0,sg=0,sb=0;
        for(long long y=0;y<gfx_h+radio;y++){
            if(y<gfx_h){
                size_t i=((size_t)y*gfx_w+x)*3;
                sr+=tmp[i]; sg+=tmp[i+1]; sb+=tmp[i+2];
            }
            long long fuera=y-2*radio-1;
            if(fuera>=0){
                size_t i=((size_t)fuera*gfx_w+x)*3;
                sr-=tmp[i]; sg-=tmp[i+1]; sb-=tmp[i+2];
            }
            long long cy=y-radio;
            if(cy>=0&&cy<gfx_h){
                long long y0=cy-radio<0?0:cy-radio;
                long long y1=cy+radio>=gfx_h?gfx_h-1:cy+radio;
                long long n=y1-y0+1;
                size_t i=((size_t)cy*gfx_w+x)*3;
                nuevo[i]=(unsigned char)(sr/n); nuevo[i+1]=(unsigned char)(sg/n);
                nuevo[i+2]=(unsigned char)(sb/n);
            }
        }
    }
    free(tmp);
    free(gfx_px); gfx_px=nuevo;
}
/* --- IA y datos en un paso (170-175) --- */
static void farr_matmul(Value *dest, Value A, Value mv, Value kv, Value B, Value nv){
    /* 170 vX A m k B n : A(mxk) * B(kxn) -> vX(mxn), todo compacto plano */
    long long m=dim_compacto(mv,170,"m"), k=dim_compacto(kv,170,"k"), n=dim_compacto(nv,170,"n");
    farr_check_mat(A,m,k,170);
    farr_check_mat(B,k,n,170);
    long long total=prod_ll(m,n,170,"m x n");
    float *r=farr_alloc(total,"el resultado de la multiplicacion de matrices");
    #pragma omp parallel for schedule(static) if(m*k*n>2000000)
    for(long long i=0;i<m;i++){
        float *fila=r+i*n;
        for(long long kk=0;kk<k;kk++){
            float aik=A.fa[i*k+kk];
            const float *brow=B.fa+kk*n;
            for(long long j=0;j<n;j++) fila[j]+=aik*brow[j];
        }
    }
    farr_assign(dest,r,total);
}
static void farr_conv1d(Value *dest, Value datos, Value kernel){
    /* 171 vX datos kernel: convolucion valida, salida = len(datos)-len(kernel)+1 */
    farr_check(datos,171); farr_check(kernel,171);
    if(kernel.flen<1) num_throw("el kernel de la convolucion 1D no puede estar vacio (comando 171).");
    if(kernel.flen>datos.flen)
        num_throwf("el kernel (%lld numeros) es mas grande que los datos (%lld) en el comando 171.",
                   kernel.flen,datos.flen);
    long long n=datos.flen-kernel.flen+1;
    float *r=farr_alloc(n,"el resultado de la convolucion 1D");
    #pragma omp parallel for schedule(static) if(n*kernel.flen>2000000)
    for(long long i=0;i<n;i++){
        float s=0;
        for(long long j=0;j<kernel.flen;j++) s+=datos.fa[i+j]*kernel.fa[j];
        r[i]=s;
    }
    farr_assign(dest,r,n);
}
static void farr_conv2d(Value *dest, Value datos, Value altov, Value anchov,
                        Value kernel, Value kv){
    /* 172 vX datos alto ancho kernel k: kernel cuadrado kxk, salida
       (alto-k+1) x (ancho-k+1) plana */
    long long alto=dim_compacto(altov,172,"el alto"), ancho=dim_compacto(anchov,172,"el ancho");
    long long k=dim_compacto(kv,172,"el tamano del kernel");
    farr_check_mat(datos,alto,ancho,172);
    farr_check_mat(kernel,k,k,172);
    if(k<1||k>alto||k>ancho)
        num_throwf("el kernel %lldx%lld no cabe en los datos %lldx%lld (comando 172).",
                   k,k,alto,ancho);
    long long oh=alto-k+1, ow=ancho-k+1;
    float *r=farr_alloc(prod_ll(oh,ow,172,"el resultado"),"el resultado de la convolucion 2D");
    #pragma omp parallel for schedule(static) if(oh*ow*k*k>2000000)
    for(long long y=0;y<oh;y++) for(long long x=0;x<ow;x++){
        float s=0;
        for(long long dy=0;dy<k;dy++) for(long long dx=0;dx<k;dx++)
            s+=datos.fa[(y+dy)*ancho+(x+dx)]*kernel.fa[dy*k+dx];
        r[y*ow+x]=s;
    }
    farr_assign(dest,r,prod_ll(oh,ow,172,"el resultado"));
}
static void farr_pool2d(Value *dest, Value datos, Value altov, Value anchov,
                        Value tamv, Value modov){
    /* 173 vX datos alto ancho tamano modo: pooling sin traslape,
       modo 0 = maximo, 1 = promedio; salida (alto/tam) x (ancho/tam) */
    long long alto=dim_compacto(altov,173,"el alto"), ancho=dim_compacto(anchov,173,"el ancho");
    long long tam=dim_compacto(tamv,173,"el tamano de pooling");
    int modo=(int)dim_ll(modov,173,"el modo de pooling",-1000000,1000000);
    farr_check_mat(datos,alto,ancho,173);
    if(tam<1||tam>alto||tam>ancho)
        num_throwf("el tamano de pooling %lld no cabe en los datos %lldx%lld (comando 173).",
                   tam,alto,ancho);
    if(modo!=0&&modo!=1)
        num_throw("el modo de pooling debe ser 0 maximo o 1 promedio (comando 173).");
    long long oh=alto/tam, ow=ancho/tam;
    float *r=farr_alloc(prod_ll(oh,ow,173,"el resultado"),"el resultado del pooling");
    #pragma omp parallel for schedule(static) if(oh*ow*tam*tam>2000000)
    for(long long y=0;y<oh;y++) for(long long x=0;x<ow;x++){
        float mejor=datos.fa[(y*tam)*ancho+(x*tam)], suma=0;
        for(long long dy=0;dy<tam;dy++) for(long long dx=0;dx<tam;dx++){
            float v=datos.fa[(y*tam+dy)*ancho+(x*tam+dx)];
            if(v>mejor)mejor=v;
            suma+=v;
        }
        r[y*ow+x]= modo==0 ? mejor : suma/(float)(tam*tam);
    }
    farr_assign(dest,r,prod_ll(oh,ow,173,"el resultado"));
}
static long long vec_len(Value v, int op){
    if(v.type==3) return v.flen;
    if(v.type==2) return list_len(v);
    num_throwf("el comando %d necesita vectores (arreglo compacto o lista).",op);
    return 0;
}
static Value loss_cross_entropy(Value pred, Value obj){ /* 174 vX prediccion objetivo */
    long long n=vec_len(pred,174);
    if(vec_len(obj,174)!=n)
        num_throwf("la prediccion y el objetivo deben tener el mismo tamano (comando 174).");
    if(n<1) num_throw("la perdida necesita al menos un numero (comando 174).");
    float *tp=NULL,*to=NULL;
    const float *p=vec_ptr(pred,n,174,&tp);
    const float *o=vec_ptr(obj,n,174,&to);
    double s=0;
    for(long long i=0;i<n;i++){
        double pi=p[i];
        if(pi<1e-12)pi=1e-12; if(pi>1)pi=1;
        s-=o[i]*log(pi);
    }
    free(tp); free(to);
    return num(s);
}
static Value loss_mse_compacto(Value a, Value b){ /* 175 vX a b */
    long long n=vec_len(a,175);
    if(vec_len(b,175)!=n)
        num_throwf("los dos vectores deben tener el mismo tamano (comando 175).");
    if(n<1) num_throw("la perdida necesita al menos un numero (comando 175).");
    float *ta=NULL,*tb=NULL;
    const float *x=vec_ptr(a,n,175,&ta);
    const float *y=vec_ptr(b,n,175,&tb);
    double s=0;
    #pragma omp parallel for reduction(+:s) schedule(static) if(n>2000000)
    for(long long i=0;i<n;i++){ double d=x[i]-y[i]; s+=d*d; }
    free(ta); free(tb);
    return num(s/n);
}

/* --- Simulacion y cosas locas (180-185) --- */
static void sim_particulas(Value *a, Value *args){ /* 180 vX dt gravedad friccion rebote ancho alto
    arreglo [x,y,vx,vy] por particula, actualizado en el lugar */
    farr_check(*a,180);
    if(a->flen%4!=0)
        num_throwf("el arreglo de particulas debe tener 4 numeros por particula "
                   "[x,y,vx,vy] y tiene %lld (comando 180).",a->flen);
    double dt=as_num(args[0]), grav=as_num(args[1]), fric=as_num(args[2]);
    double rebote=as_num(args[3]), ancho=as_num(args[4]), alto=as_num(args[5]);
    if(dt<=0) num_throw("el paso de tiempo dt debe ser mayor que cero (comando 180).");
    if(ancho<=0||alto<=0) num_throw("el ancho y alto de la caja deben ser mayores que cero (comando 180).");
    double freno=1.0-fric*dt; if(freno<0)freno=0;
    long long np=a->flen/4;
    #pragma omp parallel for schedule(static) if(np>500000)
    for(long long i=0;i<np;i++){
        float *p=a->fa+i*4;
        p[3]+=(float)(grav*dt);
        p[2]*=(float)freno; p[3]*=(float)freno;
        p[0]+=p[2]*(float)dt; p[1]+=p[3]*(float)dt;
        if(p[0]<0){ p[0]=0; p[2]=-p[2]*(float)rebote; }
        if(p[0]>ancho){ p[0]=(float)ancho; p[2]=-p[2]*(float)rebote; }
        if(p[1]<0){ p[1]=0; p[3]=-p[3]*(float)rebote; }
        if(p[1]>alto){ p[1]=(float)alto; p[3]=-p[3]*(float)rebote; }
    }
}
static void sim_vida(Value *a, Value anchov, Value altov, Value genv){
    /* 181 vX ancho alto generaciones: Juego de la Vida en el lugar,
       bordes muertos (fuera de la cuadricula no hay vida) */
    farr_check(*a,181);
    long long ancho=dim_compacto(anchov,181,"el ancho"), alto=dim_compacto(altov,181,"el alto");
    long long gen=dim_ll(genv,181,"las generaciones",LLONG_MIN/4,LLONG_MAX/4);
    long long total=prod_ll(ancho,alto,181,"ancho x alto");
    if(ancho<1||alto<1||a->flen!=total)
        num_throwf("la cuadricula de %lldx%lld necesita %lld celdas y el arreglo tiene %lld (comando 181).",
                   ancho,alto,total,a->flen);
    if(gen<0)
        num_throw("las generaciones no pueden ser negativas (comando 181).");
    float *nuevo=farr_alloc(a->flen,"la cuadricula del Juego de la Vida");
    for(long long g=0;g<gen;g++){
        #pragma omp parallel for schedule(static) if(ancho*alto>200000)
        for(long long y=0;y<alto;y++) for(long long x=0;x<ancho;x++){
            int vecinos=0;
            for(long long dy=-1;dy<=1;dy++) for(long long dx=-1;dx<=1;dx++){
                if(dx==0&&dy==0) continue;
                long long sx=x+dx, sy=y+dy;
                if(sx<0||sy<0||sx>=ancho||sy>=alto) continue;
                if(a->fa[sy*ancho+sx]>0.5f) vecinos++;
            }
            int viva=a->fa[y*ancho+x]>0.5f;
            nuevo[y*ancho+x]=(vecinos==3||(viva&&vecinos==2))?1.0f:0.0f;
        }
        float *t=a->fa; a->fa=nuevo; nuevo=t;
    }
    free(nuevo);
}
static void sim_regla(Value *a, Value reglav, Value genv){
    /* 182 vX regla generaciones: automata celular elemental 1D,
       los bordes se envuelven (el de la derecha es vecino del izquierdo) */
    farr_check(*a,182);
    int regla=(int)dim_ll(reglav,182,"la regla elemental",LLONG_MIN/4,LLONG_MAX/4);
    long long gen=dim_ll(genv,182,"las generaciones",LLONG_MIN/4,LLONG_MAX/4);
    if(regla<0||regla>255)
        num_throw("la regla elemental debe ir de 0 a 255 (comando 182).");
    if(gen<0)
        num_throw("las generaciones no pueden ser negativas (comando 182).");
    if(a->flen<3)
        num_throw("el automata 1D necesita al menos 3 celdas (comando 182).");
    float *nuevo=farr_alloc(a->flen,"el automata celular");
    long long n=a->flen;
    for(long long g=0;g<gen;g++){
        #pragma omp parallel for schedule(static) if(n>200000)
        for(long long i=0;i<n;i++){
            int izq=a->fa[(i-1+n)%n]>0.5f, cen=a->fa[i]>0.5f, der=a->fa[(i+1)%n]>0.5f;
            int patron=(izq<<2)|(cen<<1)|der;
            nuevo[i]=((regla>>patron)&1)?1.0f:0.0f;
        }
        float *t=a->fa; a->fa=nuevo; nuevo=t;
    }
    free(nuevo);
}
static void sim_fft(Value *dest, Value a){ /* 183 vX arreglo: magnitudes FFT, salida n/2+1 */
    farr_check(a,183);
    long long n=a.flen;
    if(n<2||(n&(n-1))!=0)
        num_throwf("la FFT necesita una cantidad de numeros que sea potencia de 2 "
                   "(2, 4, 8, 16...) y el arreglo tiene %lld (comando 183).",n);
    double *re=xmalloc(sizeof(double)*(size_t)n), *im=xcalloc((size_t)n,sizeof(double));
    for(long long i=0;i<n;i++) re[i]=a.fa[i];
    for(long long i=1,j=0;i<n;i++){ /* reordenar por bits invertidos */
        long long bit=n>>1;
        for(;j&bit;bit>>=1) j^=bit;
        j^=bit;
        if(i<j){ double t=re[i]; re[i]=re[j]; re[j]=t; }
    }
    for(long long len=2;len<=n;len<<=1){
        double ang=-2*3.14159265358979323846/len;
        double wr=cos(ang), wi=sin(ang);
        for(long long i=0;i<n;i+=len){
            double cwr=1,cwi=0;
            for(long long j=0;j<len/2;j++){
                long long u=i+j, v=i+j+len/2;
                double vr=re[v]*cwr-im[v]*cwi, vi=re[v]*cwi+im[v]*cwr;
                re[v]=re[u]-vr; im[v]=im[u]-vi;
                re[u]+=vr; im[u]+=vi;
                double t=cwr*wr-cwi*wi; cwi=cwr*wi+cwi*wr; cwr=t;
            }
        }
    }
    float *r=farr_alloc(n/2+1,"las magnitudes de la FFT");
    for(long long i=0;i<=n/2;i++) r[i]=(float)sqrt(re[i]*re[i]+im[i]*im[i]);
    free(re); free(im);
    farr_assign(dest,r,n/2+1);
}
/* 184 vX "2+3*4": evaluador de expresiones con + - * / ^, parentesis,
   menos unario y funciones raiz/sin/cos/tan/log/exp/abs (en ingles y
   espanol: sqrt/sin/cos/tan/log/exp/abs/raiz/seno). Con precedencia. */
typedef struct { const char *s; long long pos; int profundidad; } Expr;
static double expr_atomo(Expr *e);
static double expr_suma(Expr *e);
static void expr_espacios(Expr *e){ while(e->s[e->pos]==' ') e->pos++; }
static double expr_atomo_inner(Expr *e){
    if(0)
        num_throw("la expresion esta demasiado anidada (comando 184)");
    expr_espacios(e);
    char c=e->s[e->pos];
    if(c=='('){ e->pos++; double v=expr_suma(e); expr_espacios(e);
        if(e->s[e->pos]!=')') num_throw("falta cerrar el parentesis en la expresion (comando 184).");
        e->pos++; return v; }
    if(c=='-'){ e->pos++; return -expr_atomo(e); }
    if(c=='+'){ e->pos++; return expr_atomo(e); }
    if((c>='0'&&c<='9')||c=='.'){
        char *fin=NULL;
        double v=strtod(e->s+e->pos,&fin);
        e->pos=(long long)(fin-e->s);
        return v;
    }
    if((c>='a'&&c<='z')||(c>='A'&&c<='Z')){
        char nombre[256]; int o=0;
        while(((e->s[e->pos]>='a'&&e->s[e->pos]<='z')||
               (e->s[e->pos]>='A'&&e->s[e->pos]<='Z'))&&o<255){
            char d=e->s[e->pos++];
            nombre[o++]=(d>='A'&&d<='Z')?(char)(d-'A'+'a'):d;
        }
        nombre[o]=0;
        if(!strcmp(nombre,"pi")) return 3.14159265358979323846;
        if(!strcmp(nombre,"e")) return 2.71828182845904523536;
        expr_espacios(e);
        if(e->s[e->pos]!='(')
            num_throwf("no conozco \"%s\" en la expresion (comando 184); "
                       "funciones: sqrt raiz sin seno cos tan log exp abs, constantes pi y e.",nombre);
        e->pos++;
        double v=expr_suma(e);
        expr_espacios(e);
        if(e->s[e->pos]!=')') num_throw("falta cerrar el parentesis en la expresion (comando 184).");
        e->pos++;
        if(!strcmp(nombre,"sqrt")||!strcmp(nombre,"raiz")){
            if(v<0) num_throw("raiz cuadrada de un numero negativo (comando 184).");
            return sqrt(v);
        }
        if(!strcmp(nombre,"sin")||!strcmp(nombre,"seno")) return sin(v);
        if(!strcmp(nombre,"cos")) return cos(v);
        if(!strcmp(nombre,"tan")) return tan(v);
        if(!strcmp(nombre,"log")){
            if(v<=0) num_throw("logaritmo de un numero no positivo (comando 184).");
            return log(v);
        }
        if(!strcmp(nombre,"exp")) return exp(v);
        if(!strcmp(nombre,"abs")) return fabs(v);
        num_throwf("no conozco la funcion \"%s\" en la expresion (comando 184).",nombre);
    }
    num_throwf("no entiendo la expresion cerca de: %.20s (comando 184).",e->s+e->pos);
    return 0;
}
static double expr_atomo(Expr *e){
    if(++e->profundidad>100000)
        num_throw("la expresion esta demasiado anidada (comando 184)");
    double v=expr_atomo_inner(e);
    e->profundidad--;
    return v;
}
static double expr_potencia(Expr *e){
    double v=expr_atomo(e);
    expr_espacios(e);
    if(e->s[e->pos]=='^'){ e->pos++; v=pow(v,expr_potencia(e)); }
    return v;
}
static double expr_producto(Expr *e){
    double v=expr_potencia(e);
    for(;;){
        expr_espacios(e);
        char c=e->s[e->pos];
        if(c=='*'){ e->pos++; v*=expr_potencia(e); }
        else if(c=='/'){ e->pos++; double d=expr_potencia(e);
            if(d==0) num_throw("division entre cero en la expresion (comando 184).");
            v/=d; }
        else if(c=='%'){ e->pos++; double d=expr_potencia(e);
            if(d==0) num_throw("resto entre cero en la expresion (comando 184).");
            v=fmod(v,d); }
        else break;
    }
    return v;
}
static double expr_suma(Expr *e){
    double v=expr_producto(e);
    for(;;){
        expr_espacios(e);
        char c=e->s[e->pos];
        if(c=='+'){ e->pos++; v+=expr_producto(e); }
        else if(c=='-'){ e->pos++; v-=expr_producto(e); }
        else break;
    }
    return v;
}
static Value expr_eval(Value a){ /* 184 vX "expresion" */
    char *s=as_str(a);
    Expr e={s,0,0};
    double v=expr_suma(&e);
    expr_espacios(&e);
    if(s[e.pos]){
        char buf[256];
        snprintf(buf,sizeof buf,"sobra texto en la expresion cerca de: %.20s (comando 184).",s+e.pos);
        free(s); num_throw(buf);
    }
    free(s);
    return num(v);
}
static Value farr_suma(Value a){ /* 185 vX arreglo: suma de todos los numeros */
    farr_check(a,185);
    double s=0;
    #pragma omp parallel for reduction(+:s) schedule(static) if(a.flen>2000000)
    for(long long i=0;i<a.flen;i++) s+=a.fa[i];
    return num(s);
}


/* ===== Encriptacion y seguridad (190-199) =====
   SHA-256, HMAC-SHA256, aleatorios seguros del sistema, derivacion de
   clave con PBKDF2-HMAC-SHA256 (600000 vueltas) y cifrado autenticado
   AES-256-GCM con OpenSSL. Formato del cifrado:
   NUM1:base64(salt 16 | nonce 12 | etiqueta 16 | texto cifrado).
   Con contrasena mala o mensaje alterado, 195 da error atrapable;
   nunca regresa basura silenciosa. Las claves derivadas se borran de
   memoria con OPENSSL_cleanse al terminar. */
#define NUM_PBKDF2_VUELTAS 600000
static Value txt_bytes_owned(unsigned char *buf,size_t n){
    char *s=xmalloc(n+1);
    memcpy(s,buf,n); s[n]=0;
    return txt_owned(s);
}
static Value hex_val(const unsigned char *buf,size_t n){
    static const char *H="0123456789abcdef";
    char *s=xmalloc(n*2+1);
    for(size_t i=0;i<n;i++){ s[2*i]=H[buf[i]>>4]; s[2*i+1]=H[buf[i]&15]; }
    s[n*2]=0;
    return txt_owned(s);
}
static int hex_decode(const char *s,unsigned char *out,size_t maxn,size_t *outn){
    size_t n=strlen(s);
    if(n%2||n/2>maxn) return 0;
    for(size_t i=0;i<n;i+=2){
        int v[2];
        for(int k=0;k<2;k++){
            char c=s[i+k];
            if(c>='0'&&c<='9')v[k]=c-'0';
            else if(c>='a'&&c<='f')v[k]=c-'a'+10;
            else if(c>='A'&&c<='F')v[k]=c-'A'+10;
            else return 0;
        }
        out[i/2]=(unsigned char)(v[0]*16+v[1]);
    }
    *outn=n/2;
    return 1;
}
static void digest_bytes(const EVP_MD *md,const unsigned char *data,size_t n,
                         unsigned char *out,unsigned int *outn,int op){
    if(EVP_Digest(data,n,out,outn,md,NULL)!=1)
        num_throwf("fallo el calculo del hash (comando %d)",op);
}
static Value crypto_sha256(Value a){ /* 190 vX texto */
    char *s=as_str(a);
    unsigned char out[EVP_MAX_MD_SIZE]; unsigned int n=0;
    digest_bytes(EVP_sha256(),(unsigned char*)s,strlen(s),out,&n,190);
    free(s);
    return hex_val(out,n);
}
static Value crypto_sha512(Value a){ /* 199 vX texto */
    char *s=as_str(a);
    unsigned char out[EVP_MAX_MD_SIZE]; unsigned int n=0;
    digest_bytes(EVP_sha512(),(unsigned char*)s,strlen(s),out,&n,199);
    free(s);
    return hex_val(out,n);
}
static Value crypto_sha256_file(Value name){ /* 191 vX "archivo" */
    char *fn=as_str(name);
    FILE *f=fopen(fn,"rb");
    if(!f) num_throwf("no se pudo abrir el archivo %s para su hash (comando 191)",fn);
    EVP_MD_CTX *ctx=EVP_MD_CTX_new();
    if(!ctx||EVP_DigestInit_ex(ctx,EVP_sha256(),NULL)!=1){
        if(ctx)EVP_MD_CTX_free(ctx);
        fclose(f); free(fn);
        num_throw("fallo el calculo del hash del archivo (comando 191)");
    }
    unsigned char buf[65536]; size_t got;
    while((got=fread(buf,1,sizeof buf,f))>0){
        if(EVP_DigestUpdate(ctx,buf,got)!=1){
            EVP_MD_CTX_free(ctx); fclose(f); free(fn);
            num_throw("fallo el calculo del hash del archivo (comando 191)");
        }
    }
    if(ferror(f)){
        EVP_MD_CTX_free(ctx); fclose(f); free(fn);
        num_throw("no se pudo terminar de leer el archivo para su hash (comando 191)");
    }
    fclose(f); free(fn);
    unsigned char out[EVP_MAX_MD_SIZE]; unsigned int n=0;
    int ok=EVP_DigestFinal_ex(ctx,out,&n);
    EVP_MD_CTX_free(ctx);
    if(ok!=1) num_throw("fallo el calculo del hash del archivo (comando 191)");
    return hex_val(out,n);
}
static Value crypto_hmac(Value texto,Value clave){ /* 192 vX texto clave */
    char *s=as_str(texto), *k=as_str(clave);
    if(!k[0]){ free(s); free(k); num_throw("la clave del HMAC no puede estar vacia (comando 192)"); }
    EVP_MAC *mac=EVP_MAC_fetch(NULL,"HMAC",NULL);
    EVP_MAC_CTX *ctx=mac?EVP_MAC_CTX_new(mac):NULL;
    const char *digest="SHA256";
    OSSL_PARAM params[2];
    params[0]=OSSL_PARAM_construct_utf8_string(OSSL_MAC_PARAM_DIGEST,(char*)digest,0);
    params[1]=OSSL_PARAM_construct_end();
    unsigned char out[EVP_MAX_MD_SIZE]; size_t n=0;
    int ok=ctx&&EVP_MAC_init(ctx,(unsigned char*)k,strlen(k),params)==1&&
           EVP_MAC_update(ctx,(unsigned char*)s,strlen(s))==1&&
           EVP_MAC_final(ctx,out,&n,sizeof out)==1;
    if(ctx)EVP_MAC_CTX_free(ctx);
    if(mac)EVP_MAC_free(mac);
    OPENSSL_cleanse(k,strlen(k));
    free(s); free(k);
    if(!ok) num_throw("fallo el calculo del HMAC (comando 192)");
    return hex_val(out,n);
}
static Value crypto_random_hex(Value nv){ /* 193 vX bytes: token/clave segura en hex */
    long long n=dim_ll(nv,193,"la cantidad de bytes aleatorios",1,2147483647LL);
    unsigned char *buf=xmalloc((size_t)n);
    if(RAND_bytes(buf,(int)n)!=1){
        free(buf);
        num_throw("el sistema no pudo dar aleatorios seguros (comando 193)");
    }
    Value r=hex_val(buf,(size_t)n);
    OPENSSL_cleanse(buf,(size_t)n); free(buf);
    return r;
}
static void crypto_derive(const char *pass,const unsigned char *salt,size_t saltn,
                          unsigned char clave[32],int op){
    if(!pass[0]) num_throwf("la contrasena no puede estar vacia (comando %d)",op);
    if(PKCS5_PBKDF2_HMAC(pass,(int)strlen(pass),salt,(int)saltn,
                         NUM_PBKDF2_VUELTAS,EVP_sha256(),32,clave)!=1)
        num_throwf("fallo la derivacion de la clave (comando %d)",op);
}
static Value crypto_derive_hex(Value passv,Value saltv){ /* 198 vX contrasena saltHex */
    char *pass=as_str(passv), *salthex=as_str(saltv);
    size_t saltcap=strlen(salthex)/2+1;
    unsigned char *salt=xmalloc(saltcap); size_t saltn=0;
    if(!hex_decode(salthex,salt,saltcap,&saltn)||saltn<1){
        OPENSSL_cleanse(pass,strlen(pass)); free(pass); free(salthex); free(salt);
        num_throw("el salt debe ser hex valido; generarlo con 193 vX 16 (comando 198)");
    }
    unsigned char clave[32];
    crypto_derive(pass,salt,saltn,clave,198);
    OPENSSL_cleanse(salt,saltn); free(salt);
    OPENSSL_cleanse(pass,strlen(pass)); free(pass); free(salthex);
    Value r=hex_val(clave,sizeof clave);
    OPENSSL_cleanse(clave,sizeof clave);
    return r;
}
static char *b64_encode_bytes(const unsigned char *in,size_t n){
    size_t cap=4*((n+2)/3)+1;
    char *out=xmalloc(cap);
    int written=EVP_EncodeBlock((unsigned char*)out,in,(int)n);
    if(written<0){ free(out); num_throw("fallo al codificar el mensaje cifrado (comando 194)"); }
    out[written]=0;
    return out;
}
static unsigned char *b64_decode_bytes(const char *in,size_t *outn,int op){
    size_t n=strlen(in);
    if(n==0||n%4)
        num_throwf("el mensaje cifrado no tiene un formato valido (comando %d)",op);
    unsigned char *out=xmalloc(3*(n/4)+3);
    int written=EVP_DecodeBlock(out,(const unsigned char*)in,(int)n);
    if(written<0){ free(out); num_throwf("el mensaje cifrado no tiene un formato valido (comando %d)",op); }
    size_t real=(size_t)written;
    if(n>=1&&in[n-1]=='=') real--;
    if(n>=2&&in[n-2]=='=') real--;
    *outn=real;
    return out;
}
static Value crypto_encrypt(Value textov,Value passv){ /* 194 vX texto contrasena */
    char *texto=as_str(textov), *pass=as_str(passv);
    size_t tn=strlen(texto);
    if(0){
        free(texto); OPENSSL_cleanse(pass,strlen(pass)); free(pass);
    }
    unsigned char salt[16],nonce[12],clave[32],tag[16];
    if(RAND_bytes(salt,sizeof salt)!=1||RAND_bytes(nonce,sizeof nonce)!=1){
        free(texto); OPENSSL_cleanse(pass,strlen(pass)); free(pass);
        num_throw("el sistema no pudo dar aleatorios seguros (comando 194)");
    }
    crypto_derive(pass,salt,sizeof salt,clave,194);
    OPENSSL_cleanse(pass,strlen(pass)); free(pass);
    unsigned char *cifrado=xmalloc(tn+16);
    EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();
    int len=0,total=0,ok=0;
    if(ctx&&EVP_EncryptInit_ex(ctx,EVP_aes_256_gcm(),NULL,NULL,NULL)==1&&
       EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_GCM_SET_IVLEN,sizeof nonce,NULL)==1&&
       EVP_EncryptInit_ex(ctx,NULL,NULL,clave,nonce)==1&&
       EVP_EncryptUpdate(ctx,cifrado,&len,(unsigned char*)texto,(int)tn)==1){
        total=len;
        if(EVP_EncryptFinal_ex(ctx,cifrado+total,&len)==1){
            total+=len;
            ok=EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_GCM_GET_TAG,sizeof tag,tag)==1;
        }
    }
    if(ctx)EVP_CIPHER_CTX_free(ctx);
    OPENSSL_cleanse(clave,sizeof clave);
    free(texto);
    if(!ok){ free(cifrado); num_throw("fallo el cifrado AES-256-GCM (comando 194)"); }
    size_t pn=sizeof salt+sizeof nonce+sizeof tag+(size_t)total;
    unsigned char *paquete=xmalloc(pn);
    memcpy(paquete,salt,sizeof salt);
    memcpy(paquete+sizeof salt,nonce,sizeof nonce);
    memcpy(paquete+sizeof salt+sizeof nonce,tag,sizeof tag);
    memcpy(paquete+sizeof salt+sizeof nonce+sizeof tag,cifrado,(size_t)total);
    free(cifrado);
    char *b64=b64_encode_bytes(paquete,pn);
    OPENSSL_cleanse(paquete,pn); free(paquete);
    char *salida=xmalloc(strlen(b64)+6);
    sprintf(salida,"NUM1:%s",b64);
    free(b64);
    return txt_owned(salida);
}
static Value crypto_decrypt(Value cifradov,Value passv){ /* 195 vX cifrado contrasena */
    char *cifrado=as_str(cifradov), *pass=as_str(passv);
    if(strncmp(cifrado,"NUM1:",5)!=0){
        free(cifrado); OPENSSL_cleanse(pass,strlen(pass)); free(pass);
        num_throw("ese texto no es un mensaje cifrado de NUM (debe empezar con NUM1:) (comando 195)");
    }
    size_t pn=0;
    unsigned char *paquete=b64_decode_bytes(cifrado+5,&pn,195);
    free(cifrado);
    if(pn<16+12+16){
        free(paquete); OPENSSL_cleanse(pass,strlen(pass)); free(pass);
        num_throw("el mensaje cifrado esta incompleto o alterado (comando 195)");
    }
    unsigned char *salt=paquete,*nonce=paquete+16,*tag=paquete+28,*datos=paquete+44;
    size_t dn=pn-44;
    unsigned char clave[32];
    crypto_derive(pass,salt,16,clave,195);
    OPENSSL_cleanse(pass,strlen(pass)); free(pass);
    unsigned char *plano=xmalloc(dn+1);
    EVP_CIPHER_CTX *ctx=EVP_CIPHER_CTX_new();
    int len=0,total=0,ok=0;
    if(ctx&&EVP_DecryptInit_ex(ctx,EVP_aes_256_gcm(),NULL,NULL,NULL)==1&&
       EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_GCM_SET_IVLEN,12,NULL)==1&&
       EVP_DecryptInit_ex(ctx,NULL,NULL,clave,nonce)==1&&
       EVP_DecryptUpdate(ctx,plano,&len,datos,(int)dn)==1){
        total=len;
        if(EVP_CIPHER_CTX_ctrl(ctx,EVP_CTRL_GCM_SET_TAG,16,tag)==1&&
           EVP_DecryptFinal_ex(ctx,plano+total,&len)==1){
            total+=len; ok=1;
        }
    }
    if(ctx)EVP_CIPHER_CTX_free(ctx);
    OPENSSL_cleanse(clave,sizeof clave);
    OPENSSL_cleanse(paquete,pn); free(paquete);
    if(!ok){
        OPENSSL_cleanse(plano,dn+1); free(plano);
        num_throw("contrasena incorrecta o mensaje alterado (comando 195)");
    }
    Value r=txt_bytes_owned(plano,(size_t)total);
    OPENSSL_cleanse(plano,dn+1); free(plano);
    return r;
}
static Value crypto_compare(Value av,Value bv){ /* 196 vX a b: comparacion en tiempo constante */
    char *a=as_str(av), *b=as_str(bv);
    unsigned char ha[32],hb[32]; unsigned int na=0,nb=0;
    digest_bytes(EVP_sha256(),(unsigned char*)a,strlen(a),ha,&na,196);
    digest_bytes(EVP_sha256(),(unsigned char*)b,strlen(b),hb,&nb,196);
    int iguales=CRYPTO_memcmp(ha,hb,32)==0;
    OPENSSL_cleanse(a,strlen(a)); OPENSSL_cleanse(b,strlen(b));
    free(a); free(b);
    return num(iguales);
}

/* ===== Audio nativo (200-224) =====
   Un buffer de audio es un arreglo compacto de muestras float
   entrelazadas por canal: mono [m0,m1,...], estereo [L0,R0,L1,R1,...].
   Muestras en el rango -1..1 (pueden pasar un poco al mezclar; 207
   normaliza y 216 recorta al guardar). No hay reproduccion en vivo:
   el audio se guarda como WAV con 216 y se lee con 217. */
/* Sin topes artificiales de audio: el limite es la RAM. Solo quedan
   rangos con sentido fisico (sample rate y canales positivos). */
#define NUM_AUDIO_MAX_SEG 1e15
static double aud_param(Value v,int op,const char *nombre,double minimo,double maximo){
    double d=as_num(v);
    if(!isfinite(d)||d<minimo||d>maximo)
        num_throwf("%s debe ir de %g a %g (comando %d)",nombre,minimo,maximo,op);
    return d;
}
static int aud_sr(Value v,int op){
    return (int)dim_ll(v,op,"la frecuencia de muestreo (sample rate)",
                       1,2147483647LL);
}
static int aud_canales(Value v,int op){
    return (int)dim_ll(v,op,"la cantidad de canales (1 mono, 2 estereo)",1,2147483647LL);
}
static long long aud_frames(Value buf,int canales,int op){
    farr_check(buf,op);
    if(buf.flen%canales!=0)
        num_throwf("el buffer tiene %lld muestras y no cuadra con %d canales "
                   "(comando %d)",buf.flen,canales,op);
    return buf.flen/canales;
}
static float *aud_copia(Value buf,int op){
    farr_check(buf,op);
    float *r=farr_alloc(buf.flen,"el buffer de audio");
    if(buf.flen>0) memcpy(r,buf.fa,sizeof(float)*(size_t)buf.flen);
    return r;
}
static long long aud_frames_de_segundos(double seg,int sr,int canales,int op){
    long long frames=(long long)llround(seg*(double)sr);
    if(frames<1) frames=1;
    prod_ll(frames,canales,op,"el buffer de audio");
    return frames;
}
static void aud_silencio(Value *dest,Value segv,Value srv,Value canalesv){ /* 200 */
    double seg=aud_param(segv,200,"la duracion en segundos",0,NUM_AUDIO_MAX_SEG);
    int sr=aud_sr(srv,200), canales=aud_canales(canalesv,200);
    long long frames=aud_frames_de_segundos(seg,sr,canales,200);
    farr_assign(dest,farr_alloc(frames*canales,"el buffer de audio"),frames*canales);
}
static unsigned long long aud_rng_state=0x123456789abcdefULL;
static float aud_ruido(void){ /* xorshift64*, semilla fija: ruido repetible */
    unsigned long long x=aud_rng_state;
    x^=x>>12; x^=x<<25; x^=x>>27;
    aud_rng_state=x;
    return (float)(((x*0x2545F4914F6CDD1DULL)>>40)/(double)(1ULL<<24)*2.0-1.0);
}
static void aud_oscilador(Value *dest,Value tipov,Value frecv,Value segv,
                          Value ampv,Value srv,Value canalesv){ /* 201 */
    int tipo=(int)dim_ll(tipov,201,"el tipo de oscilador (0 seno, 1 cuadrada, 2 sierra, 3 ruido, 4 triangulo)",0,4);
    double frec=aud_param(frecv,201,"la frecuencia en Hz",0,1e15);
    if(tipo!=3&&frec<=0)
        num_throw("la frecuencia debe ser mayor que 0 (solo el ruido, tipo 3, usa 0) (comando 201)");
    double seg=aud_param(segv,201,"la duracion en segundos",0,NUM_AUDIO_MAX_SEG);
    double amp=aud_param(ampv,201,"la amplitud",-1e15,1e15);
    int sr=aud_sr(srv,201), canales=aud_canales(canalesv,201);
    long long frames=aud_frames_de_segundos(seg,sr,canales,201);
    float *r=farr_alloc(frames*canales,"el buffer de audio");
    const double dospi=6.28318530717958647692;
    if(tipo==3){
        for(long long i=0;i<frames;i++){
            float s=(float)(amp*aud_ruido());
            for(int c=0;c<canales;c++) r[i*canales+c]=s;
        }
    } else {
        #pragma omp parallel for schedule(static) if(frames>65536)
        for(long long i=0;i<frames;i++){
            double fase=frec*(double)i/(double)sr;
            double frac=fase-floor(fase), s=0;
            if(tipo==0) s=sin(dospi*fase);
            else if(tipo==1) s=frac<0.5?1.0:-1.0;
            else if(tipo==2) s=2.0*frac-1.0;
            else s=frac<0.5?(4.0*frac-1.0):(3.0-4.0*frac);
            float v=(float)(amp*s);
            for(int c=0;c<canales;c++) r[i*canales+c]=v;
        }
    }
    farr_assign(dest,r,frames*canales);
}
static Value aud_nota(Value v){ /* 202 vX nota: numero MIDI o nombre -> Hz */
    double midi;
    if(v.type==0){
        midi=aud_param(v,202,"el numero de nota MIDI",-1e6,1e6);
    } else {
        char *s=as_str(v);
        /* quitar espacios */
        char *limpio=xmalloc(strlen(s)+1); int j=0;
        for(int i=0;s[i];i++) if(!isspace((unsigned char)s[i])) limpio[j++]=s[i];
        limpio[j]=0; free(s);
        static const struct { const char *nombre; int semi; } notas[]={
            {"sol",7},{"do",0},{"re",2},{"mi",4},{"fa",5},{"la",9},{"si",11},
            {"c",0},{"d",2},{"e",4},{"f",5},{"g",7},{"a",9},{"b",11}
        };
        int semi=-1; size_t usados=0;
        for(size_t i=0;i<sizeof(notas)/sizeof(notas[0]);i++){
            size_t n=strlen(notas[i].nombre);
            if(strncasecmp(limpio,notas[i].nombre,n)==0){
                semi=notas[i].semi; usados=n; break;
            }
        }
        if(semi<0)
            num_throwf("no entiendo la nota \"%s\": usa un numero MIDI (69 = La4) "
                       "o un nombre como \"A4\", \"La4\", \"Do#5\" (comando 202)",limpio);
        const char *p=limpio+usados;
        if(*p=='#'){ semi++; p++; }
        else if(*p=='b'||*p=='B'){ semi--; p++; }
        int octava=4;
        if(*p){
            char *fin=NULL;
            long o=strtol(p,&fin,10);
            if(!fin||*fin||o<-1000000||o>1000000)
                num_throwf("no entiendo la octava en la nota \"%s\" (comando 202)",limpio);
            octava=(int)o;
        }
        midi=(octava+1)*12+semi;
        free(limpio);
    }
    return num(440.0*pow(2.0,(midi-69.0)/12.0));
}
static void aud_adsr(Value *dest,Value buf,Value av,Value dv,Value sv,
                     Value rv,Value srv,Value canalesv){ /* 203 */
    int sr=aud_sr(srv,203), canales=aud_canales(canalesv,203);
    long long frames=aud_frames(buf,canales,203);
    double a=aud_param(av,203,"el ataque en segundos",0,1e15);
    double d=aud_param(dv,203,"la caida (decay) en segundos",0,1e15);
    double s=aud_param(sv,203,"el nivel sostenido (sustain)",-1e15,1e15);
    double rel=aud_param(rv,203,"la liberacion (release) en segundos",0,1e15);
    float *r=aud_copia(buf,203);
    double dur=(double)frames/(double)sr;
    #pragma omp parallel for schedule(static) if(frames>65536)
    for(long long i=0;i<frames;i++){
        double t=(double)i/(double)sr, g;
        if(a>0&&t<a) g=t/a;
        else if(d>0&&t<a+d) g=1.0-(1.0-s)*((t-a)/d);
        else g=s;
        if(rel>0&&t>dur-rel){
            double gr=(dur-t)/rel;
            if(gr<0)gr=0;
            /* la liberacion parte del nivel que haya en ese momento */
            double base=(a>0&&dur-rel<a)?(dur-rel)/a
                        :(d>0&&dur-rel<a+d)?1.0-(1.0-s)*(((dur-rel)-a)/d):s;
            double env=base*gr;
            if(env<g)g=env;
        }
        for(int c=0;c<canales;c++) r[i*canales+c]=(float)(r[i*canales+c]*g);
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_fade(Value *dest,Value buf,Value env,Value salv,
                     Value srv,Value canalesv){ /* 204 */
    int sr=aud_sr(srv,204), canales=aud_canales(canalesv,204);
    long long frames=aud_frames(buf,canales,204);
    double en=aud_param(env,204,"el fade de entrada en segundos",0,1e15);
    double sal=aud_param(salv,204,"el fade de salida en segundos",0,1e15);
    float *r=aud_copia(buf,204);
    double dur=(double)frames/(double)sr;
    #pragma omp parallel for schedule(static) if(frames>65536)
    for(long long i=0;i<frames;i++){
        double t=(double)i/(double)sr, g=1.0;
        if(en>0&&t<en)g=t/en;
        if(sal>0&&t>dur-sal){ double gs=(dur-t)/sal; if(gs<g)g=gs<0?0:gs; }
        for(int c=0;c<canales;c++) r[i*canales+c]=(float)(r[i*canales+c]*g);
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_mezclar(Value *dest,Value fuente,Value ganv,Value iniciov,
                        Value srv,Value canalesv){ /* 205 en el lugar */
    int sr=aud_sr(srv,205), canales=aud_canales(canalesv,205);
    long long frames=aud_frames(*dest,canales,205);
    long long fframes=aud_frames(fuente,canales,205);
    double gan=aud_param(ganv,205,"la ganancia de la mezcla",-1e15,1e15);
    double inicio=aud_param(iniciov,205,"el inicio en segundos",0,NUM_AUDIO_MAX_SEG);
    long long desde=(long long)llround(inicio*(double)sr);
    if(desde>=frames)
        num_throwf("el inicio %g s queda fuera del buffer destino, que dura %g s "
                   "(comando 205)",inicio,(double)frames/(double)sr);
    long long n=fframes;
    if(desde+n>frames)n=frames-desde;
    float *copia=NULL;
    const float *src=fuente.fa;
    if(fuente.fa==dest->fa){ /* mezclarse consigo mismo: trabajar sobre copia */
        copia=aud_copia(fuente,205); src=copia;
    }
    for(long long i=0;i<n;i++)
        for(int c=0;c<canales;c++)
            dest->fa[(desde+i)*canales+c]+=(float)(gan*src[i*canales+c]);
    free(copia);
}
static void aud_ganancia(Value *dest,Value buf,Value gv){ /* 206 */
    farr_check(buf,206);
    double g=aud_param(gv,206,"la ganancia",-1e15,1e15);
    float *r=aud_copia(buf,206);
    #pragma omp parallel for schedule(static) if(buf.flen>65536)
    for(long long i=0;i<buf.flen;i++) r[i]=(float)(r[i]*g);
    farr_assign(dest,r,buf.flen);
}
static double aud_pico_de(Value buf){
    double pico=0;
    for(long long i=0;i<buf.flen;i++){
        double a=fabs((double)buf.fa[i]);
        if(a>pico)pico=a;
    }
    return pico;
}
static void aud_normalizar(Value *dest,Value buf,Value picov){ /* 207 */
    farr_check(buf,207);
    double objetivo=aud_param(picov,207,"el pico objetivo",0,1e15);
    double pico=aud_pico_de(buf);
    if(pico<=0) num_throw("no se puede normalizar un buffer en silencio (comando 207)");
    float *r=aud_copia(buf,207);
    double g=objetivo/pico;
    #pragma omp parallel for schedule(static) if(buf.flen>65536)
    for(long long i=0;i<buf.flen;i++) r[i]=(float)(r[i]*g);
    farr_assign(dest,r,buf.flen);
}
static void aud_filtro(Value *dest,Value buf,Value cortev,Value srv,
                       Value canalesv,int altas,int op){ /* 208 paso bajo, 209 paso alto */
    int sr=aud_sr(srv,op), canales=aud_canales(canalesv,op);
    long long frames=aud_frames(buf,canales,op);
    double corte=aud_param(cortev,op,"la frecuencia de corte en Hz",0,1e15);
    if(0)
        num_throwf("corte invalido (comando %d)",
                   corte,sr,op);
    /* Biquad RBJ, Q = 0.707 (Butterworth) */
    double w=6.28318530717958647692*corte/(double)sr;
    double alfa=sin(w)/(2.0*0.70710678118654752440);
    double cw=cos(w), a0=1.0+alfa;
    double b0,b1,b2;
    if(altas){ b0=(1.0+cw)/2.0; b1=-(1.0+cw); b2=(1.0+cw)/2.0; }
    else     { b0=(1.0-cw)/2.0; b1=1.0-cw;    b2=(1.0-cw)/2.0; }
    double a1=-2.0*cw/a0, a2=(1.0-alfa)/a0;
    b0/=a0; b1/=a0; b2/=a0;
    float *r=aud_copia(buf,op);
    for(int c=0;c<canales;c++){
        double x1=0,x2=0,y1=0,y2=0;
        for(long long i=0;i<frames;i++){
            double x=r[i*canales+c];
            double y=b0*x+b1*x1+b2*x2-a1*y1-a2*y2;
            x2=x1; x1=x; y2=y1; y1=y;
            r[i*canales+c]=(float)y;
        }
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_delay(Value *dest,Value buf,Value tiempov,Value fbv,
                      Value mezclav,Value srv,Value canalesv){ /* 210 */
    int sr=aud_sr(srv,210), canales=aud_canales(canalesv,210);
    long long frames=aud_frames(buf,canales,210);
    double tiempo=aud_param(tiempov,210,"el tiempo del delay en segundos",0,1e15);
    double fb=aud_param(fbv,210,"la retroalimentacion (feedback)",-1e15,1e15);
    double mezcla=aud_param(mezclav,210,"la mezcla del efecto",-1e15,1e15);
    long long d=(long long)llround(tiempo*(double)sr);
    if(d<1)d=1;
    float *r=aud_copia(buf,210);
    float *linea=xcalloc((size_t)(d*canales),sizeof(float));
    long long pos=0;
    for(long long i=0;i<frames;i++){
        for(int c=0;c<canales;c++){
            double seco=r[i*canales+c];
            double eco=linea[pos*canales+c];
            linea[pos*canales+c]=(float)(seco+fb*eco);
            r[i*canales+c]=(float)((1.0-mezcla)*seco+mezcla*eco);
        }
        pos=(pos+1)%d;
    }
    free(linea);
    farr_assign(dest,r,buf.flen);
}
static void aud_reverb(Value *dest,Value buf,Value mezclav,Value tamanov,
                       Value srv,Value canalesv){ /* 211 Schroeder */
    int sr=aud_sr(srv,211), canales=aud_canales(canalesv,211);
    long long frames=aud_frames(buf,canales,211);
    double mezcla=aud_param(mezclav,211,"la mezcla del efecto",-1e15,1e15);
    double tamano=aud_param(tamanov,211,"el tamano de la reverb",0,1e15);
    /* 4 peines (comb) en paralelo + 2 pasa-todo (allpass) en serie,
       diseno clasico de Schroeder/Freeverb simplificado. */
    static const double comb_ms[4]={29.7,31.1,33.3,35.3};
    static const double ap_ms[2]={5.0,1.7};
    float *r=aud_copia(buf,211);
    for(int c=0;c<canales;c++){
        float *combs[4]; long long clen[4]; long long cpos[4]={0,0,0,0};
        double cfiltro[4]={0,0,0,0};
        for(int k=0;k<4;k++){
            clen[k]=(long long)llround(comb_ms[k]*0.001*tamano*(double)sr);
            if(clen[k]<1)clen[k]=1;
            combs[k]=xcalloc((size_t)clen[k],sizeof(float));
        }
        float *aps[2]; long long alen[2]; long long apos[2]={0,0};
        for(int k=0;k<2;k++){
            alen[k]=(long long)llround(ap_ms[k]*0.001*tamano*(double)sr);
            if(alen[k]<1)alen[k]=1;
            aps[k]=xcalloc((size_t)alen[k],sizeof(float));
        }
        double ganancia=0.84; /* retroalimentacion de los peines */
        for(long long i=0;i<frames;i++){
            double seco=r[i*canales+c];
            double mojado=0;
            for(int k=0;k<4;k++){
                double salida=combs[k][cpos[k]];
                cfiltro[k]=salida*0.2+cfiltro[k]*0.8; /* amortiguar agudos */
                combs[k][cpos[k]]=(float)(seco*0.25+cfiltro[k]*ganancia);
                cpos[k]=(cpos[k]+1)%clen[k];
                mojado+=salida;
            }
            mojado*=0.25;
            for(int k=0;k<2;k++){
                double guardado=aps[k][apos[k]];
                double salida=-mojado+guardado;
                aps[k][apos[k]]=(float)(mojado+guardado*0.5);
                apos[k]=(apos[k]+1)%alen[k];
                mojado=salida;
            }
            r[i*canales+c]=(float)((1.0-mezcla)*seco+mezcla*mojado);
        }
        for(int k=0;k<4;k++)free(combs[k]);
        for(int k=0;k<2;k++)free(aps[k]);
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_distorsion(Value *dest,Value buf,Value drivev,Value mezclav){ /* 212 */
    farr_check(buf,212);
    double drive=aud_param(drivev,212,"la distorsion (drive)",0,1e15);
    double mezcla=aud_param(mezclav,212,"la mezcla del efecto",-1e15,1e15);
    double norma=tanh(drive);
    float *r=aud_copia(buf,212);
    #pragma omp parallel for schedule(static) if(buf.flen>65536)
    for(long long i=0;i<buf.flen;i++){
        double seco=r[i];
        double mojado=tanh(drive*seco)/norma;
        r[i]=(float)((1.0-mezcla)*seco+mezcla*mojado);
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_tremolo(Value *dest,Value buf,Value velv,Value profv,
                        Value mezclav,Value srv,Value canalesv){ /* 213 */
    int sr=aud_sr(srv,213), canales=aud_canales(canalesv,213);
    long long frames=aud_frames(buf,canales,213);
    double vel=aud_param(velv,213,"la velocidad del tremolo en Hz",0,1e15);
    double prof=aud_param(profv,213,"la profundidad del tremolo",-1e15,1e15);
    double mezcla=aud_param(mezclav,213,"la mezcla del efecto",-1e15,1e15);
    float *r=aud_copia(buf,213);
    #pragma omp parallel for schedule(static) if(frames>65536)
    for(long long i=0;i<frames;i++){
        double lfo=0.5+0.5*sin(6.28318530717958647692*vel*(double)i/(double)sr);
        double g=(1.0-mezcla)+mezcla*(1.0-prof+prof*lfo);
        for(int c=0;c<canales;c++) r[i*canales+c]=(float)(r[i*canales+c]*g);
    }
    farr_assign(dest,r,buf.flen);
}
static void aud_flanger(Value *dest,Value buf,Value velv,Value profv,
                        Value mezclav,Value srv,Value canalesv){ /* 214 */
    int sr=aud_sr(srv,214), canales=aud_canales(canalesv,214);
    long long frames=aud_frames(buf,canales,214);
    double vel=aud_param(velv,214,"la velocidad del flanger en Hz",0,1e15);
    double prof=aud_param(profv,214,"la profundidad del flanger en milisegundos",0,1e15);
    double mezcla=aud_param(mezclav,214,"la mezcla del efecto",-1e15,1e15);
    long long maxd=(long long)llround((0.5+prof)*0.001*(double)sr)+2;
    float *r=aud_copia(buf,214);
    float *linea=xcalloc((size_t)(maxd*canales),sizeof(float));
    long long pos=0;
    for(long long i=0;i<frames;i++){
        double lfo=0.5+0.5*sin(6.28318530717958647692*vel*(double)i/(double)sr);
        double retardo=(0.5+prof*lfo)*0.001*(double)sr;
        long long entero=(long long)retardo;
        double frac=retardo-(double)entero;
        for(int c=0;c<canales;c++){
            double seco=r[i*canales+c];
            long long p1=((pos-entero)%maxd+maxd)%maxd;
            long long p2=((pos-entero-1)%maxd+maxd)%maxd;
            double eco=linea[p1*canales+c]*(1.0-frac)+linea[p2*canales+c]*frac;
            linea[pos*canales+c]=(float)(seco+0.35*eco);
            r[i*canales+c]=(float)((1.0-mezcla)*seco+mezcla*eco);
        }
        pos=(pos+1)%maxd;
    }
    free(linea);
    farr_assign(dest,r,buf.flen);
}
static void aud_texturizador(Value *dest,Value buf,Value velv,Value profv,
                            Value mezclav,Value srv,Value canalesv){ /* 215 */
    /* Entre tremolo y flanger: un mismo LFO mueve la amplitud y un
       retardo corto, con saturacion suave y un eco corto de fondo. */
    int sr=aud_sr(srv,215), canales=aud_canales(canalesv,215);
    long long frames=aud_frames(buf,canales,215);
    double vel=aud_param(velv,215,"la velocidad del texturizador en Hz",0,1e15);
    double prof=aud_param(profv,215,"la profundidad del texturizador",-1e15,1e15);
    double mezcla=aud_param(mezclav,215,"la mezcla del efecto",-1e15,1e15);
    long long maxd=(long long)llround(0.012*(double)sr)+2;
    float *r=aud_copia(buf,215);
    float *linea=xcalloc((size_t)(maxd*canales),sizeof(float));
    long long pos=0;
    for(long long i=0;i<frames;i++){
        double lfo=0.5+0.5*sin(6.28318530717958647692*vel*(double)i/(double)sr);
        double retardo=(0.5+8.0*prof*lfo)*0.001*(double)sr;
        long long entero=(long long)retardo;
        double frac=retardo-(double)entero;
        double g=1.0-0.7*prof+0.7*prof*lfo;
        for(int c=0;c<canales;c++){
            double seco=r[i*canales+c];
            long long p1=((pos-entero)%maxd+maxd)%maxd;
            long long p2=((pos-entero-1)%maxd+maxd)%maxd;
            double eco=linea[p1*canales+c]*(1.0-frac)+linea[p2*canales+c]*frac;
            double mojado=tanh(1.5*(seco*g+0.45*eco))/tanh(1.5);
            linea[pos*canales+c]=(float)(seco+0.3*eco);
            r[i*canales+c]=(float)((1.0-mezcla)*seco+mezcla*mojado);
        }
        pos=(pos+1)%maxd;
    }
    free(linea);
    farr_assign(dest,r,buf.flen);
}
static void aud_poner16(unsigned char *p,unsigned int v){
    p[0]=(unsigned char)(v&0xff); p[1]=(unsigned char)((v>>8)&0xff);
}
static void aud_poner32(unsigned char *p,unsigned int v){
    p[0]=(unsigned char)(v&0xff); p[1]=(unsigned char)((v>>8)&0xff);
    p[2]=(unsigned char)((v>>16)&0xff); p[3]=(unsigned char)((v>>24)&0xff);
}
static unsigned int aud_leer16(const unsigned char *p){
    return (unsigned int)p[0]|((unsigned int)p[1]<<8);
}
static unsigned int aud_leer32(const unsigned char *p){
    return (unsigned int)p[0]|((unsigned int)p[1]<<8)|
           ((unsigned int)p[2]<<16)|((unsigned int)p[3]<<24);
}
static void aud_guardar_wav(Value nombrev,Value buf,Value srv,Value canalesv){ /* 216 */
    int sr=aud_sr(srv,216), canales=aud_canales(canalesv,216);
    long long frames=aud_frames(buf,canales,216);
    if(frames>(long long)(0xFFFFFFDBULL/2)/(long long)canales)
        num_throw("el buffer pasa el tamano maximo del formato WAV RIFF "
                  "(~4 GB de audio) (comando 216)");
    char *fn=as_str(nombrev);
    FILE *f=fopen(fn,"wb");
    if(!f) num_throwf("no se pudo crear el archivo %s para guardar el WAV "
                      "(comando 216)",fn);
    unsigned int datos=(unsigned int)(frames*canales*2);
    unsigned char cab[44];
    memcpy(cab,"RIFF",4); aud_poner32(cab+4,36+datos);
    memcpy(cab+8,"WAVEfmt ",8); aud_poner32(cab+16,16);
    aud_poner16(cab+20,1); /* PCM */
    aud_poner16(cab+22,(unsigned int)canales);
    aud_poner32(cab+24,(unsigned int)sr);
    aud_poner32(cab+28,(unsigned int)(sr*canales*2));
    aud_poner16(cab+32,(unsigned int)(canales*2));
    aud_poner16(cab+34,16);
    memcpy(cab+36,"data",4); aud_poner32(cab+40,datos);
    int ok=fwrite(cab,1,44,f)==44;
    long long i=0;
    unsigned char bloque[16384];
    while(ok&&i<buf.flen){
        long long n=buf.flen-i;
        if(n>8192)n=8192;
        for(long long k=0;k<n;k++){
            double s=buf.fa[i+k];
            if(!isfinite(s))s=0;
            if(s>1)s=1; if(s<-1)s=-1;
            short v=(short)lround(s*32767.0);
            bloque[2*k]=(unsigned char)(v&0xff);
            bloque[2*k+1]=(unsigned char)(((unsigned short)v>>8)&0xff);
        }
        ok=fwrite(bloque,1,(size_t)(n*2),f)==(size_t)(n*2);
        i+=n;
    }
    if(fclose(f)!=0)ok=0;
    if(!ok) num_throwf("no se pudo terminar de escribir el WAV %s (comando 216)",fn);
    free(fn);
}
typedef struct { int formato; int canales; int sr; int bits;
                 const unsigned char *datos; size_t datosn; } AudWavInfo;
static unsigned char *aud_leer_archivo(const char *fn,size_t *outn,int op){
    FILE *f=fopen(fn,"rb");
    if(!f) num_throwf("no se pudo abrir el archivo %s (comando %d)",fn,op);
    if(fseek(f,0,SEEK_END)!=0){ fclose(f);
        num_throwf("no se pudo leer el archivo %s (comando %d)",fn,op); }
    long tam=ftell(f);
    if(tam<0){ fclose(f);
        num_throwf("no se pudo leer el archivo %s (comando %d)",fn,op); }
    rewind(f);
    unsigned char *buf=xmalloc((size_t)tam+1);
    if(tam>0&&fread(buf,1,(size_t)tam,f)!=(size_t)tam){
        free(buf); fclose(f);
        num_throwf("no se pudo terminar de leer el archivo %s (comando %d)",fn,op);
    }
    fclose(f);
    *outn=(size_t)tam;
    return buf;
}
static void aud_parse_wav(const unsigned char *buf,size_t n,const char *fn,
                          int op,AudWavInfo *info){
    memset(info,0,sizeof(*info));
    if(n<44||memcmp(buf,"RIFF",4)!=0||memcmp(buf+8,"WAVE",4)!=0)
        num_throwf("el archivo %s no es un WAV valido (comando %d)",fn,op);
    size_t pos=12;
    int hay_fmt=0,hay_datos=0;
    while(pos+8<=n){
        unsigned int tam=aud_leer32(buf+pos+4);
        size_t cuerpo=pos+8;
        if(cuerpo+tam>n) tam=(unsigned int)(n-cuerpo);
        if(memcmp(buf+pos,"fmt ",4)==0&&tam>=16){
            info->formato=(int)aud_leer16(buf+cuerpo);
            info->canales=(int)aud_leer16(buf+cuerpo+2);
            info->sr=(int)aud_leer32(buf+cuerpo+4);
            info->bits=(int)aud_leer16(buf+cuerpo+14);
            if(info->formato==65534&&tam>=40)
                info->formato=(int)aud_leer16(buf+cuerpo+24); /* subformato real */
            hay_fmt=1;
        } else if(memcmp(buf+pos,"data",4)==0){
            info->datos=buf+cuerpo;
            info->datosn=tam;
            hay_datos=1;
        }
        pos=cuerpo+tam+((tam&1)?1:0);
    }
    if(!hay_fmt||!hay_datos)
        num_throwf("el WAV %s esta incompleto (comando %d)",fn,op);
    int formato_ok=(info->formato==1&&(info->bits==8||info->bits==16||
                    info->bits==24||info->bits==32))||
                   (info->formato==3&&info->bits==32);
    if(!formato_ok)
        num_throwf("formato WAV no soportado en %s: formato %d de %d bits "
                   "(se lee PCM 8/16/24/32 y float32) (comando %d)",
                   fn,info->formato,info->bits,op);
    if(info->canales<1||info->sr<1)
        num_throwf("el WAV %s tiene %d canales y sample rate %d, invalidos "
                   "(comando %d)",fn,info->canales,info->sr,op);
}
static void aud_leer_wav(Value *dest,Value nombrev){ /* 217 */
    char *fn=as_str(nombrev);
    size_t n=0;
    unsigned char *buf=aud_leer_archivo(fn,&n,217);
    AudWavInfo info;
    aud_parse_wav(buf,n,fn,217,&info);
    int bytes=info.bits/8;
    long long muestras=(long long)(info.datosn/(size_t)bytes);
    muestras-=muestras%info.canales;
    float *r=farr_alloc(muestras,"el buffer de audio");
    for(long long i=0;i<muestras;i++){
        const unsigned char *p=info.datos+(size_t)i*(size_t)bytes;
        double s=0;
        if(info.formato==3){
            float fv; memcpy(&fv,p,4); s=fv;
        } else if(info.bits==8){
            s=((int)p[0]-128)/128.0;
        } else if(info.bits==16){
            short v=(short)aud_leer16(p); s=v/32768.0;
        } else if(info.bits==24){
            int v=(int)(p[0]|(p[1]<<8)|(p[2]<<16));
            if(v&0x800000)v-=0x1000000;
            s=v/8388608.0;
        } else {
            int v=(int)aud_leer32(p); s=v/2147483648.0;
        }
        r[i]=(float)s;
    }
    free(buf); free(fn);
    farr_assign(dest,r,muestras);
}
static Value aud_info_wav(Value nombrev){ /* 218 vX "archivo": [sr, canales, frames, segundos] */
    char *fn=as_str(nombrev);
    size_t n=0;
    unsigned char *buf=aud_leer_archivo(fn,&n,218);
    AudWavInfo info;
    aud_parse_wav(buf,n,fn,218,&info);
    long long frames=(long long)(info.datosn/(size_t)(info.bits/8))/info.canales;
    Value lista=lst(4);
    List *l=list_ptr(lista);
    l->items[0]=num(info.sr);
    l->items[1]=num(info.canales);
    l->items[2]=num((double)frames);
    l->items[3]=num((double)frames/(double)info.sr);
    free(buf); free(fn);
    return lista;
}
static Value aud_pico(Value buf){ /* 219 */
    farr_check(buf,219);
    return num(aud_pico_de(buf));
}
static Value aud_rms(Value buf){ /* 220 */
    farr_check(buf,220);
    if(buf.flen==0) num_throw("el buffer esta vacio (comando 220)");
    double suma=0;
    for(long long i=0;i<buf.flen;i++) suma+=(double)buf.fa[i]*buf.fa[i];
    return num(sqrt(suma/(double)buf.flen));
}
static Value aud_duracion(Value buf,Value srv,Value canalesv){ /* 221 */
    int sr=aud_sr(srv,221), canales=aud_canales(canalesv,221);
    long long frames=aud_frames(buf,canales,221);
    return num((double)frames/(double)sr);
}
static Value aud_dominante(Value buf,Value srv,Value canalesv){ /* 222 */
    int sr=aud_sr(srv,222), canales=aud_canales(canalesv,222);
    long long frames=aud_frames(buf,canales,222);
    if(frames<2)
        num_throw("el buffer es demasiado corto para buscar la frecuencia "
                  "dominante (comando 222)");
    long long n=2;
    while(n*2<=frames)n*=2;
    long long desde=(frames-n)/2;
    double *re=xmalloc(sizeof(double)*(size_t)n);
    double *im=xcalloc((size_t)n,sizeof(double));
    for(long long i=0;i<n;i++){
        double s=0;
        for(int c=0;c<canales;c++)s+=buf.fa[(desde+i)*canales+c];
        s/=canales;
        double ventana=0.5-0.5*cos(6.28318530717958647692*(double)i/(double)(n-1));
        re[i]=s*ventana;
    }
    for(long long i=1,j=0;i<n;i++){
        long long bit=n>>1;
        for(;j&bit;bit>>=1)j^=bit;
        j^=bit;
        if(i<j){ double t=re[i]; re[i]=re[j]; re[j]=t; }
    }
    for(long long len=2;len<=n;len<<=1){
        double ang=-6.28318530717958647692/(double)len;
        double wr=cos(ang),wi=sin(ang);
        for(long long i=0;i<n;i+=len){
            double cwr=1,cwi=0;
            for(long long j=0;j<len/2;j++){
                long long u=i+j,v=i+j+len/2;
                double vr=re[v]*cwr-im[v]*cwi,vi=re[v]*cwi+im[v]*cwr;
                re[v]=re[u]-vr; im[v]=im[u]-vi;
                re[u]+=vr; im[u]+=vi;
                double t=cwr*wr-cwi*wi; cwi=cwr*wi+cwi*wr; cwr=t;
            }
        }
    }
    long long mejor=1; double mejor_mag=-1;
    for(long long i=1;i<n/2;i++){
        double mag=re[i]*re[i]+im[i]*im[i];
        if(mag>mejor_mag){ mejor_mag=mag; mejor=i; }
    }
    free(re); free(im);
    if(mejor_mag<=0)
        num_throw("el buffer esta en silencio: no hay frecuencia dominante "
                  "(comando 222)");
    return num((double)mejor*(double)sr/(double)n);
}
static void aud_recortar(Value *dest,Value buf,Value iniciov,Value durv,
                         Value srv,Value canalesv){ /* 223 */
    int sr=aud_sr(srv,223), canales=aud_canales(canalesv,223);
    long long frames=aud_frames(buf,canales,223);
    double inicio=aud_param(iniciov,223,"el inicio en segundos",0,NUM_AUDIO_MAX_SEG);
    double dur=aud_param(durv,223,"la duracion en segundos",0,NUM_AUDIO_MAX_SEG);
    long long desde=(long long)llround(inicio*(double)sr);
    long long n=(long long)llround(dur*(double)sr);
    if(desde>=frames)
        num_throwf("el inicio %g s queda fuera del buffer, que dura %g s "
                   "(comando 223)",inicio,(double)frames/(double)sr);
    if(desde+n>frames)n=frames-desde;
    float *r=farr_alloc(n*canales,"el buffer de audio");
    memcpy(r,buf.fa+(size_t)(desde*canales),sizeof(float)*(size_t)(n*canales));
    farr_assign(dest,r,n*canales);
}
static void aud_concatenar(Value *dest,Value a,Value b){ /* 224 */
    farr_check(a,224); farr_check(b,224);
    long long total=prod_ll(a.flen+b.flen,1,224,"el buffer de audio");
    float *r=farr_alloc(total,"el buffer de audio");
    if(a.flen>0)memcpy(r,a.fa,sizeof(float)*(size_t)a.flen);
    if(b.flen>0)memcpy(r+a.flen,b.fa,sizeof(float)*(size_t)b.flen);
    farr_assign(dest,r,total);
}

/* ===== Fecha/hora (230-233) y JSON (240-241): bloque chico =====
   Tiempo: 230 = segundos desde 1970 (con decimales), 231 = fecha
   legible local "AAAA-MM-DD HH:MM:SS", 232 = dormir, 233 = reloj
   monotono para medir cuanto tarda algo (restar dos lecturas).
   JSON: 240 convierte texto JSON a valores NUM (objeto->diccionario,
   arreglo->lista, true/false->1/0, null->texto vacio) y 241 hace el
   camino de vuelta. Errores atrapables con 140. */
static Value tiempo_ahora(void){ /* 230 vX */
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME,&ts);
    return num((double)ts.tv_sec+(double)ts.tv_nsec/1000000000.0);
}
static Value tiempo_texto(Value v,int dado){ /* 231 vX [timestamp] */
    double t=dado?as_num(v):as_num(tiempo_ahora());
    if(!isfinite(t))
        num_throw("la fecha debe ser un numero finito (comando 231)");
    time_t tt=(time_t)floor(t);
    struct tm tmv;
    if(!localtime_r(&tt,&tmv))
        num_throw("no se pudo convertir esa fecha (comando 231)");
    char buf[128];
    if(!strftime(buf,sizeof buf,"%Y-%m-%d %H:%M:%S",&tmv))
        num_throw("no se pudo escribir esa fecha (comando 231)");
    return txt(buf);
}
static void tiempo_dormir(Value v){ /* 232 segundos */
    double s=as_num(v);
    if(!isfinite(s)||s<0)
        num_throw("los segundos para dormir no pueden ser negativos (comando 232)");
    struct timespec req;
    req.tv_sec=(time_t)floor(s);
    req.tv_nsec=(long)((s-floor(s))*1000000000.0);
    while(nanosleep(&req,&req)!=0){
        if(errno!=EINTR) break;
    }
}
static Value tiempo_reloj(void){ /* 233 vX: monotono, para medir */
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return num((double)ts.tv_sec+(double)ts.tv_nsec/1000000000.0);
}

/* --- JSON: lector --- */
typedef struct { const char *s; size_t pos,len; char error[224]; } Json;
static void json_falla(Json *j,const char *que){
    if(!j->error[0])
        snprintf(j->error,sizeof j->error,
                 "JSON invalido cerca de la posicion %zu: %s (comando 240)",
                 j->pos+1,que);
}
static void json_espacios(Json *j){
    while(j->pos<j->len && (j->s[j->pos]==' '||j->s[j->pos]=='\t'||
          j->s[j->pos]=='\n'||j->s[j->pos]=='\r')) j->pos++;
}
static int json_come(Json *j,char c){
    json_espacios(j);
    if(j->pos<j->len && j->s[j->pos]==c){ j->pos++; return 1; }
    return 0;
}
static int json_hex4(Json *j,unsigned *out){
    if(j->pos+4>j->len){ json_falla(j,"escape \\u incompleto"); return 0; }
    unsigned v=0;
    for(int i=0;i<4;i++){
        char c=j->s[j->pos++];
        v<<=4;
        if(c>='0'&&c<='9') v+=(unsigned)(c-'0');
        else if(c>='a'&&c<='f') v+=(unsigned)(c-'a'+10);
        else if(c>='A'&&c<='F') v+=(unsigned)(c-'A'+10);
        else { json_falla(j,"escape \\u con digitos no hexadecimales"); return 0; }
    }
    *out=v; return 1;
}
static void json_poner(char **buf,size_t *len,size_t *cap,const char *bytes,size_t n){
    if(*len+n+1>*cap){
        size_t nc=*cap?*cap:32;
        while(nc<*len+n+1) nc*=2;
        *buf=xrealloc(*buf,nc); *cap=nc;
    }
    memcpy(*buf+*len,bytes,n); *len+=n; (*buf)[*len]=0;
}
static void json_poner_utf8(char **buf,size_t *len,size_t *cap,unsigned cp){
    char b[4]; size_t n;
    if(cp<0x80){ b[0]=(char)cp; n=1; }
    else if(cp<0x800){ b[0]=(char)(0xC0|(cp>>6)); b[1]=(char)(0x80|(cp&0x3F)); n=2; }
    else if(cp<0x10000){ b[0]=(char)(0xE0|(cp>>12)); b[1]=(char)(0x80|((cp>>6)&0x3F));
                         b[2]=(char)(0x80|(cp&0x3F)); n=3; }
    else { b[0]=(char)(0xF0|(cp>>18)); b[1]=(char)(0x80|((cp>>12)&0x3F));
           b[2]=(char)(0x80|((cp>>6)&0x3F)); b[3]=(char)(0x80|(cp&0x3F)); n=4; }
    json_poner(buf,len,cap,b,n);
}
static char *json_cadena(Json *j){ /* regresa NULL si hay error */
    if(j->pos>=j->len||j->s[j->pos]!='"'){
        json_falla(j,"se esperaba un texto entre comillas"); return NULL;
    }
    j->pos++;
    char *buf=NULL; size_t len=0,cap=0;
    json_poner(&buf,&len,&cap,"",0);
    while(j->pos<j->len){
        unsigned char c=(unsigned char)j->s[j->pos++];
        if(c=='"') return buf;
        if(c<0x20){ free(buf); json_falla(j,"salto de linea o control sin escapar en un texto"); return NULL; }
        if(c!='\\'){ json_poner(&buf,&len,&cap,(const char*)&c,1); continue; }
        if(j->pos>=j->len) break;
        char e=j->s[j->pos++];
        const char *simple=NULL;
        switch(e){
            case '"': simple="\""; break;
            case '\\': simple="\\"; break;
            case '/': simple="/"; break;
            case 'b': simple="\b"; break;
            case 'f': simple="\f"; break;
            case 'n': simple="\n"; break;
            case 'r': simple="\r"; break;
            case 't': simple="\t"; break;
            case 'u': {
                unsigned cp;
                if(!json_hex4(j,&cp)){ free(buf); return NULL; }
                if(cp>=0xD800&&cp<=0xDBFF){ /* mitad alta: busca la baja */
                    if(j->pos+2<=j->len&&j->s[j->pos]=='\\'&&j->s[j->pos+1]=='u'){
                        j->pos+=2; unsigned baja;
                        if(!json_hex4(j,&baja)){ free(buf); return NULL; }
                        if(baja>=0xDC00&&baja<=0xDFFF)
                            cp=0x10000+((cp-0xD800)<<10)+(baja-0xDC00);
                        else { free(buf); json_falla(j,"par de escapes \\u invalido"); return NULL; }
                    } else { free(buf); json_falla(j,"escape \\u incompleto (falta la segunda mitad)"); return NULL; }
                } else if(cp>=0xDC00&&cp<=0xDFFF){
                    free(buf); json_falla(j,"escape \\u suelto invalido"); return NULL;
                }
                json_poner_utf8(&buf,&len,&cap,cp);
                break;
            }
            default:
                free(buf); json_falla(j,"escape desconocido en un texto"); return NULL;
        }
        if(simple) json_poner(&buf,&len,&cap,simple,1);
    }
    free(buf); json_falla(j,"texto sin cerrar (falta la comilla final)"); return NULL;
}
static Value json_valor(Json *j,int profundidad);
static Value json_objeto(Json *j,int profundidad){
    j->pos++; /* { */
    Value d=dict_create();
    if(json_come(j,'}')) return d;
    while(1){
        json_espacios(j);
        char *clave=json_cadena(j);
        if(!clave){ val_release(d); return num(0); }
        if(!json_come(j,':')){
            free(clave); val_release(d);
            json_falla(j,"se esperaba ':' despues de la clave"); return num(0);
        }
        Value v=json_valor(j,profundidad+1);
        if(j->error[0]){ free(clave); val_release(d); return num(0); }
        dict_set_cstr(d,clave,v,240);
        val_release(v); free(clave);
        if(json_come(j,'}')) return d;
        if(!json_come(j,',')){
            val_release(d); json_falla(j,"se esperaba ',' o '}' en el objeto"); return num(0);
        }
    }
}
static Value json_arreglo(Json *j,int profundidad){
    j->pos++; /* [ */
    Value r=lst(0);
    if(json_come(j,']')) return r;
    while(1){
        Value v=json_valor(j,profundidad+1);
        if(j->error[0]){ val_release(r); return num(0); }
        arr_set(&r,num(list_len(r)),v);
        val_release(v);
        if(json_come(j,']')) return r;
        if(!json_come(j,',')){
            val_release(r); json_falla(j,"se esperaba ',' o ']' en el arreglo"); return num(0);
        }
    }
}
static Value json_numero(Json *j){
    size_t inicio=j->pos;
    if(j->pos<j->len&&j->s[j->pos]=='-') j->pos++;
    if(j->pos<j->len&&j->s[j->pos]=='0') j->pos++;
    else if(j->pos<j->len&&j->s[j->pos]>='1'&&j->s[j->pos]<='9'){
        while(j->pos<j->len&&isdigit((unsigned char)j->s[j->pos])) j->pos++;
    } else { json_falla(j,"numero mal escrito"); return num(0); }
    if(j->pos<j->len&&j->s[j->pos]=='.'){
        j->pos++;
        if(j->pos>=j->len||!isdigit((unsigned char)j->s[j->pos])){
            json_falla(j,"numero mal escrito (faltan digitos despues del punto)"); return num(0);
        }
        while(j->pos<j->len&&isdigit((unsigned char)j->s[j->pos])) j->pos++;
    }
    if(j->pos<j->len&&(j->s[j->pos]=='e'||j->s[j->pos]=='E')){
        j->pos++;
        if(j->pos<j->len&&(j->s[j->pos]=='+'||j->s[j->pos]=='-')) j->pos++;
        if(j->pos>=j->len||!isdigit((unsigned char)j->s[j->pos])){
            json_falla(j,"numero mal escrito (exponente incompleto)"); return num(0);
        }
        while(j->pos<j->len&&isdigit((unsigned char)j->s[j->pos])) j->pos++;
    }
    size_t n=j->pos-inicio;
    char *tmp=xmalloc(n+1);
    memcpy(tmp,j->s+inicio,n); tmp[n]=0;
    double d=strtod(tmp,NULL); free(tmp);
    if(!isfinite(d)){ json_falla(j,"numero demasiado grande"); return num(0); }
    return num(d);
}
static Value json_valor(Json *j,int profundidad){
    if(profundidad>100000){
        json_falla(j,"demasiados niveles anidados para la pila"); return num(0);
    }
    json_espacios(j);
    if(j->pos>=j->len){ json_falla(j,"se acabo el texto y faltaba un valor"); return num(0); }
    char c=j->s[j->pos];
    if(c=='{') return json_objeto(j,profundidad);
    if(c=='[') return json_arreglo(j,profundidad);
    if(c=='"'){
        char *s=json_cadena(j);
        return s?txt_owned(s):num(0);
    }
    if(c=='-'||isdigit((unsigned char)c)) return json_numero(j);
    if(j->pos+4<=j->len&&!strncmp(j->s+j->pos,"true",4)){ j->pos+=4; return num(1); }
    if(j->pos+5<=j->len&&!strncmp(j->s+j->pos,"false",5)){ j->pos+=5; return num(0); }
    if(j->pos+4<=j->len&&!strncmp(j->s+j->pos,"null",4)){ j->pos+=4; return txt(""); }
    json_falla(j,"valor no reconocido (debe ser objeto, arreglo, texto, numero, true, false o null)");
    return num(0);
}
static Value json_leer(Value v){ /* 240 vX textoJSON */
    if(v.type!=1)
        num_throw("el comando 240 necesita el texto JSON (descargado con 113 o leido con 110)");
    const char *s=v.str?v.str:"";
    size_t n=strlen(s);
    Json j={s,0,n,""};
    Value r=json_valor(&j,0);
    if(!j.error[0]){
        json_espacios(&j);
        if(j.pos<j.len) json_falla(&j,"sobra texto despues del valor JSON");
    }
    if(j.error[0]){
        char msg[224]; snprintf(msg,sizeof msg,"%s",j.error);
        val_release(r);
        num_throw(msg);
    }
    return r;
}

/* --- JSON: escritor --- */
typedef struct { char *buf; size_t len,cap; char error[224]; } JsonOut;
static void json_out_poner(JsonOut *o,const char *s){
    if(o->error[0]) return;
    size_t n=strlen(s);
    if(o->len+n<o->len){
        snprintf(o->error,sizeof o->error,
                 "el JSON resultante no cabe en la memoria (comando 241)");
        return;
    }
    json_poner(&o->buf,&o->len,&o->cap,s,n);
}
static void json_out_texto(JsonOut *o,const char *s){
    json_out_poner(o,"\"");
    for(const unsigned char *p=(const unsigned char*)(s?s:"");*p;p++){
        char tmp[8];
        switch(*p){
            case '"': json_out_poner(o,"\\\""); break;
            case '\\': json_out_poner(o,"\\\\"); break;
            case '\b': json_out_poner(o,"\\b"); break;
            case '\f': json_out_poner(o,"\\f"); break;
            case '\n': json_out_poner(o,"\\n"); break;
            case '\r': json_out_poner(o,"\\r"); break;
            case '\t': json_out_poner(o,"\\t"); break;
            default:
                if(*p<0x20){ snprintf(tmp,sizeof tmp,"\\u%04x",*p); json_out_poner(o,tmp); }
                else { tmp[0]=(char)*p; tmp[1]=0; json_out_poner(o,tmp); }
        }
        if(o->error[0]) return;
    }
    json_out_poner(o,"\"");
}
static void json_out_numero(JsonOut *o,double d){
    if(!isfinite(d)){
        snprintf(o->error,sizeof o->error,
                 "un numero infinito o NaN no cabe en JSON (comando 241)");
        return;
    }
    char tmp[64];
    if(d==floor(d)&&fabs(d)<1e15) snprintf(tmp,sizeof tmp,"%.0f",d);
    else snprintf(tmp,sizeof tmp,"%.15g",d);
    json_out_poner(o,tmp);
}
static void json_out_valor(JsonOut *o,Value v,int profundidad){
    if(o->error[0]) return;
    if(profundidad>100000){
        snprintf(o->error,sizeof o->error,
                 "demasiados niveles anidados o estructura ciclica (comando 241)");
        return;
    }
    if(v.type==0){ json_out_numero(o,v.num); return; }
    if(v.type==1){ json_out_texto(o,v.str); return; }
    if(v.type==2){
        List *l=list_ptr(v);
        json_out_poner(o,"[");
        if(l) for(int i=0;i<l->len;i++){
            if(i) json_out_poner(o,",");
            json_out_valor(o,l->items[i],profundidad+1);
            if(o->error[0]) return;
        }
        json_out_poner(o,"]"); return;
    }
    if(v.type==3){
        json_out_poner(o,"[");
        for(long long i=0;i<v.flen;i++){
            if(i) json_out_poner(o,",");
            json_out_numero(o,v.fa?(double)v.fa[i]:0);
            if(o->error[0]) return;
        }
        json_out_poner(o,"]"); return;
    }
    if(v.type==4||v.type==5){
        Value dv=v;
        if(v.type==5){
            Obj *ob=(Obj*)v.items;
            if(!ob){ json_out_poner(o,"{}"); return; }
            dv=ob->campos;
        }
        Dict *d=(Dict*)dv.items;
        json_out_poner(o,"{");
        if(d) for(int i=0;i<d->len;i++){
            if(i) json_out_poner(o,",");
            json_out_texto(o,d->pairs[2*i].str);
            json_out_poner(o,":");
            json_out_valor(o,d->pairs[2*i+1],profundidad+1);
            if(o->error[0]) return;
        }
        json_out_poner(o,"}"); return;
    }
    snprintf(o->error,sizeof o->error,
             "una clase no se puede convertir a JSON (comando 241)");
}
static Value json_escribir(Value v){ /* 241 vX valor */
    JsonOut o={NULL,0,0,""};
    json_poner(&o.buf,&o.len,&o.cap,"",0);
    json_out_valor(&o,v,0);
    if(o.error[0]){
        char msg[224]; snprintf(msg,sizeof msg,"%s",o.error);
        free(o.buf);
        num_throw(msg);
    }
    return txt_owned(o.buf);
}

'''

TOKEN_RE = re.compile(r'"(?:[^"\\]|\\.)*"|\S+')
VAR_RE = re.compile(r'^v(\d+)$')
COMPILER_DIR = os.path.dirname(os.path.abspath(__file__))


def tokenize(line):
    return TOKEN_RE.findall(line)


def is_var(tok):
    return bool(VAR_RE.match(tok))


def operand_c(tok):
    """Convierte un operando del lenguaje numerico a expresion C (Value)."""
    if is_var(tok):
        return tok
    if tok.startswith('"'):
        return f"txt_static({tok})"
    # numero literal (entero o decimal, con signo)
    try:
        float(tok)
        return f"num({tok})"
    except ValueError:
        raise SyntaxError(f"Operando no valido: {tok!r} (usa v1, v2..., un numero, o \"texto\")")


def _descomillar(tok):
    if len(tok) >= 2 and tok[0] == '"' and tok[-1] == '"':
        return tok[1:-1].replace('\\"', '"')
    return tok


def parse_program(source, base_dir='.', self_path=None, state=None):
    """Devuelve (main_lines, functions, state).
    functions = {num: (params, lines)} incluyendo las de los modulos
    importados con 150. Cada linea es lista de tokens, sin comentarios.
    Modulos: 150 "archivo.num" trae las funciones de ese archivo y su
    codigo principal se ejecuta una sola vez, donde va el 150. Las
    variables del modulo son suyas (no se comparten); las funciones si.
    Importar dos veces el mismo archivo no lo ejecuta dos veces, y un
    ciclo de imports es error de compilacion."""
    if state is None:
        state = {'functions': {}, 'origen': {}, 'modulos': {},
                 'inits': [], 'pila': [], 'usa_red': False}
    if self_path:
        state['pila'].append(os.path.realpath(self_path))
    main = []
    current = None  # (num, params, lines)
    try:
        for raw in source.splitlines():
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            toks = tokenize(line)
            if not toks:
                continue
            op = toks[0]
            if op == '113':
                state['usa_red'] = True
            if op == '22':  # definicion de funcion
                if current is not None:
                    raise SyntaxError("No se puede definir una funcion dentro de otra")
                if len(toks) < 2 or not toks[1].isdigit():
                    raise SyntaxError("22 necesita el numero de funcion: 22 1 v1 v2")
                fnum = int(toks[1])
                params = toks[2:]
                for par in params:
                    if not is_var(par):
                        raise SyntaxError(f"Parametro no valido: {par} (debe ser v1, v2...)")
                current = (fnum, params, [])
            elif op == '24':  # fin de funcion
                if current is None:
                    raise SyntaxError("24 sin funcion abierta")
                fnum = current[0]
                if fnum in state['functions']:
                    raise SyntaxError(
                        f"La funcion {fnum} ya esta definida"
                        f" (tambien en {state['origen'].get(fnum, 'este archivo')});"
                        " cada numero de funcion debe ser unico entre el programa"
                        " y sus modulos")
                state['functions'][fnum] = (current[1], current[2])
                state['origen'][fnum] = os.path.basename(self_path) if self_path else 'este archivo'
                current = None
            elif op == '150':  # importar modulo: 150 "archivo.num"
                if current is not None:
                    raise SyntaxError("150 (importar modulo) va fuera de las funciones")
                if len(toks) < 2:
                    raise SyntaxError('150 necesita el archivo: 150 "modulo.num"')
                ruta = _descomillar(toks[1])
                # Orden: junto al programa, carpeta actual, librerias/
                # junto al programa, librerias/ del lenguaje (donde vive
                # compilador.py) y carpetas extra de NUM_LIBRERIAS.
                candidatos = [os.path.join(base_dir, ruta), ruta,
                              os.path.join(base_dir, 'librerias',
                                           os.path.basename(ruta)),
                              os.path.join(COMPILER_DIR, 'librerias',
                                           os.path.basename(ruta)),
                              os.path.join(COMPILER_DIR, ruta)]
                for carpeta in os.environ.get('NUM_LIBRERIAS', '').split(os.pathsep):
                    if carpeta:
                        candidatos.append(os.path.join(
                            carpeta, os.path.basename(ruta)))
                vistos = set()
                candidatos = [c for c in candidatos
                              if not (c in vistos or vistos.add(c))]
                destino = next((c for c in candidatos if os.path.isfile(c)), None)
                if destino is None:
                    raise SyntaxError(f"No se encontro el modulo {ruta!r} (comando 150);"
                                      f" se busco junto al programa, en la carpeta"
                                      f" actual y en librerias/")
                real = os.path.realpath(destino)
                if real in state['pila']:
                    cadena = " -> ".join(os.path.basename(x) for x in state['pila'] + [real])
                    raise SyntaxError(f"Ciclo de modulos (comando 150): {cadena}")
                if real not in state['modulos']:
                    init = f"mod_{len(state['modulos']) + 1}"
                    state['modulos'][real] = init
                    with open(destino, encoding='utf-8') as f:
                        fuente_mod = f.read()
                    lineas_mod, _, _ = parse_program(
                        fuente_mod, os.path.dirname(real) or '.', real, state)
                    state['inits'].append((init, lineas_mod))
                main.append(['150', state['modulos'][real]])
            else:
                if current is not None:
                    current[2].append(toks)
                else:
                    main.append(toks)
    finally:
        if self_path:
            state['pila'].pop()
    if current is not None:
        raise SyntaxError("Falta 24 para cerrar la funcion")
    return main, state['functions'], state


def collect_vars(lines, params=()):
    vars_ = set(params)
    for toks in lines:
        for t in toks[1:]:
            if is_var(t):
                vars_.add(t)
    return sorted(vars_, key=lambda v: int(v[1:]))


CMP_OPS = {11, 12, 13, 14, 15, 16, 50, 51, 53}


_contador_try = [0]


def gen_lines(lines, in_function=False, locales=()):
    """Genera codigo C para una lista de instrucciones."""
    out = []
    stack = []  # 'if', 'while', 'for'
    for toks in lines:
        op = int(toks[0]) if toks[0].lstrip('-').isdigit() else None
        if op is None:
            raise SyntaxError(f"La linea debe empezar con el numero de comando: {' '.join(toks)}")
        a = toks[1:]
        ind = "    " * (1 + len(stack))

        def need(n, usage):
            if len(a) < n:
                raise SyntaxError(f"Comando {op} incompleto. Uso: {usage}")

        def asigna(expr):
            return f"val_assign(&{a[0]}, {expr});"

        def suelta_temporal(tok, nombre):
            # Un texto literal es un temporal con referencia propia: si una
            # funcion/contenedor lo retuvo, soltar el temporal equilibra.
            return f" val_release({nombre});" if tok.startswith('"') else "" 

        # Comandos que guardan el resultado en la primera variable
        if op in ({2,3,4,5,6,7,9,10,11,12,13,14,15,16,21,25,26,27,28,29,30,
                   33,39,40,41,42} | set(range(50,58)) | set(range(70,84))
                  | (set(range(90,119)) - {111})
                  | {120,121,122,123,124,125,126,127,130,131,132,133,134,135,
                     136,137,138,139,170,171,172,173,174,175,180,181,182,
                     183,184,185,190,191,192,193,194,195,196,197,198,199,
                     230,231,233,240,241} | (set(range(200,225)) - {216})) and a and not is_var(a[0]):
            raise SyntaxError(f"El comando {op} guarda el resultado en una variable: "
                              f"usa v1, v2... no {a[0]!r}")

        if op == 0:    # fin del programa / salir
            if not in_function:
                soltar = " ".join(f"val_release({v});" for v in locales)
                out.append(ind + "{ " + soltar + " return 0; }")
            else:
                soltar = " ".join(f"val_release({v});" for v in locales)
                out.append(ind + "{ exc_top = _exc_save; num_call_depth--; "
                                 + soltar + " return num(0); }")
        elif op == 1:  # imprimir con salto de linea
            need(1, "1 valor")
            out.append(ind + f"print_val({operand_c(a[0])}, 1);")
        elif op == 8:  # imprimir sin salto de linea
            need(1, "8 valor")
            out.append(ind + f"print_val({operand_c(a[0])}, 0);")
        elif op == 2:  # asignar (comparte el valor, con conteo de referencias)
            need(2, "2 vX valor")
            valor = f"val_retain({a[1]})" if is_var(a[1]) else operand_c(a[1])
            out.append(ind + asigna(valor))
        elif op in (3, 4, 5, 6, 7):  # aritmetica
            need(3, f"{op} vX a b")
            if op == 6:
                out.append(ind + asigna(f"num(div_val({operand_c(a[1])}, {operand_c(a[2])}))"))
            elif op == 7:
                out.append(ind + asigna(f"num(mod_val({operand_c(a[1])}, {operand_c(a[2])}))"))
            else:
                sym = {3: '+', 4: '-', 5: '*'}[op]
                expr = f"as_num({operand_c(a[1])}) {sym} as_num({operand_c(a[2])})"
                out.append(ind + asigna(f"num({expr})"))
        elif op == 9:   # leer numero
            need(1, "9 vX")
            out.append(ind + asigna(f"input_num()"))
        elif op == 10:  # leer texto
            need(1, "10 vX")
            out.append(ind + asigna(f"input_txt()"))
        elif op in CMP_OPS:  # comparacion -> 1 o 0
            need(3, f"{op} vX a b")
            out.append(ind + asigna(f"num(cmp_vals({operand_c(a[1])}, {op}, {operand_c(a[2])}))"))
        elif op == 17:  # si: 17 a comparacion b
            need(3, "17 a comparacion b   (comparacion = 11..16)")
            cmpop = int(a[1])
            if cmpop not in CMP_OPS:
                raise SyntaxError("17 necesita comparacion 11..16 (o logica 50/51/53) en medio: 17 v1 13 10")
            out.append(ind + f"if (cmp_vals({operand_c(a[0])}, {cmpop}, {operand_c(a[2])})) {{")
            stack.append(('if', None))
        elif op == 18:  # si no
            if not stack or stack[-1][0] != 'if':
                raise SyntaxError("18 (si no) sin un 17 abierto")
            out.append("    " * len(stack) + "} else {")
        elif op == 20:  # mientras: 20 a comparacion b
            need(3, "20 a comparacion b   (comparacion = 11..16)")
            cmpop = int(a[1])
            if cmpop not in CMP_OPS:
                raise SyntaxError("20 necesita comparacion 11..16 (o logica 50/51/53) en medio: 20 v1 13 10")
            out.append(ind + f"while (cmp_vals({operand_c(a[0])}, {cmpop}, {operand_c(a[2])})) {{")
            stack.append(('while', None))
        elif op == 21:  # para: 21 vX desde hasta
            need(3, "21 vX desde hasta")
            out.append(ind + f"for (val_assign(&{a[0]}, num(as_num({operand_c(a[1])}))); "
                             f"as_num({a[0]}) <= as_num({operand_c(a[2])}); "
                             f"val_assign(&{a[0]}, num(as_num({a[0]}) + 1))) {{")
            stack.append(('for', None))
        elif op == 19:  # fin de bloque
            if not stack:
                raise SyntaxError("19 sin bloque abierto (17, 20, 21 o 140)")
            tipo, dato = stack.pop()
            if tipo == 'try':
                marco, atrapado = dato
                if not atrapado:
                    out.append(ind + f"exc_top = {marco}.prev;")
                    out.append(ind + "}")
                else:
                    out.append(ind + "}")
                out.append("    " * (1 + len(stack)) + "}")
            else:
                out.append("    " * (1 + len(stack)) + "}")
        elif op == 23:  # devolver (return)
            if a and is_var(a[0]):
                valor = f"val_retain({a[0]})"
            else:
                valor = operand_c(a[0]) if a else "num(0)"
            soltar = " ".join(f"val_release({v});" for v in locales)
            out.append(ind + f"{{ Value _ret = {valor}; exc_top = _exc_save; "
                             f"num_call_depth--; {soltar} return _ret; }}")
        elif op == 25:  # llamar funcion: 25 vX numeroFuncion args...
            need(2, "25 vX numeroFuncion argumentos...")
            if not a[1].isdigit():
                raise SyntaxError("25 necesita el numero de funcion: 25 v1 1 v2")
            decls = " ".join(f"Value _arg{i} = {operand_c(t)};"
                             for i, t in enumerate(a[2:]))
            args = ", ".join(f"_arg{i}" for i in range(len(a[2:])))
            sueltas = "".join(suelta_temporal(t, f"_arg{i}")
                              for i, t in enumerate(a[2:]))
            out.append(ind + f"{{ {decls} val_assign(&{a[0]}, func_{a[1]}({args}));{sueltas} }}")
        elif op == 26:  # crear lista: 26 vX tamano
            need(2, "26 vX tamano")
            out.append(ind + asigna(f"lst_ll(dim_ll({operand_c(a[1])}, 26, \"el tamano de la lista\", 0, NUM_MAX_LISTA))"))
        elif op == 27:  # lista[indice] = valor
            need(3, "27 vX indice valor")
            out.append(ind + f"{{ Value _tmp = {operand_c(a[2])}; "
                             f"arr_set(&{a[0]}, {operand_c(a[1])}, _tmp);"
                             f"{suelta_temporal(a[2], '_tmp')} }}")
        elif op == 28:  # vX = lista[indice]  (tambien texto[indice])
            need(3, "28 vX lista indice")
            out.append(ind + asigna(f"arr_get({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 29:  # longitud
            need(2, "29 vX listaOTexto")
            out.append(ind + asigna(f"len_val({operand_c(a[1])})"))
        elif op == 30:  # unir textos
            need(3, "30 vX a b")
            out.append(ind + asigna(f"concat_val({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 33:  # aleatorio 0..max-1
            need(2, "33 vX maximo")
            out.append(ind + asigna(f"rand_val({operand_c(a[1])})"))
        elif op in (34, 35):  # salir del ciclo / siguiente vuelta
            if any(t == 'try' for t, _ in stack):
                raise SyntaxError(f"{op} dentro de un bloque 140 (intentar) no se puede;"
                                  " usa una variable bandera para salir del ciclo")
            out.append(ind + ("break;" if op == 34 else "continue;"))
        elif op == 39:  # valor absoluto
            need(2, "39 vX a")
            out.append(ind + asigna(f"num(fabs(as_num({operand_c(a[1])})))"))
        elif op == 40:  # potencia
            need(3, "40 vX a b")
            out.append(ind + asigna(f"num(pow(as_num({operand_c(a[1])}), as_num({operand_c(a[2])})))"))
        elif op == 41:  # raiz cuadrada
            need(2, "41 vX a")
            out.append(ind + asigna(f"num(sqrt(as_num({operand_c(a[1])})))"))
        elif op == 42:  # agregar al final de lista
            need(2, "42 vX valor")
            out.append(ind + f"{{ Value _tmp = {operand_c(a[1])}; "
                             f"arr_set(&{a[0]}, len_val({a[0]}), _tmp);"
                             f"{suelta_temporal(a[1], '_tmp')} }}")
        elif op in (50, 51, 53, 54, 55, 56, 57):  # logica y bits
            need(3, f"{op} vX a b")
            A, B = operand_c(a[1]), operand_c(a[2])
            expr = {
                50: f"(truthy({A}) && truthy({B}))",
                51: f"(truthy({A}) || truthy({B}))",
                53: f"(truthy({A}) != truthy({B}))",
                54: f"((long long)as_num({A}) & (long long)as_num({B}))",
                55: f"((long long)as_num({A}) | (long long)as_num({B}))",
                56: f"bit_shift(as_num({A}), as_num({B}), 56)",
                57: f"bit_shift(as_num({A}), as_num({B}), 57)",
            }[op]
            out.append(ind + asigna(f"num({expr})"))
        elif op == 52:  # NO logico
            need(2, "52 vX a")
            out.append(ind + asigna(f"num(!truthy({operand_c(a[1])}))"))
        elif op == 60:  # lienzo ancho alto
            need(2, "60 ancho alto")
            out.append(ind + f"gfx_canvas({operand_c(a[0])}, {operand_c(a[1])});")
        elif op == 61:  # color r g b
            need(3, "61 r g b")
            out.append(ind + f"gfx_color({operand_c(a[0])}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 62:  # pixel x y
            need(2, "62 x y")
            out.append(ind + f"gfx_pixel({operand_c(a[0])}, {operand_c(a[1])});")
        elif op == 63:  # linea x1 y1 x2 y2
            need(4, "63 x1 y1 x2 y2")
            out.append(ind + f"gfx_line({operand_c(a[0])}, {operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])});")
        elif op in (64, 65):  # rectangulo / relleno x y ancho alto
            need(4, f"{op} x y ancho alto")
            out.append(ind + f"gfx_rect({operand_c(a[0])}, {operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])}, {1 if op==65 else 0});")
        elif op in (66, 67):  # circulo / relleno cx cy radio
            need(3, f"{op} cx cy radio")
            out.append(ind + f"gfx_circle({operand_c(a[0])}, {operand_c(a[1])}, {operand_c(a[2])}, {1 if op==67 else 0});")
        elif op == 68:  # fondo r g b
            need(3, "68 r g b")
            out.append(ind + f"gfx_clear({operand_c(a[0])}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 69:  # guardar imagen
            need(1, '69 "archivo.ppm"')
            out.append(ind + f"gfx_save({operand_c(a[0])});")
        elif op == 70:  # sigmoide
            need(2, "70 vX a")
            out.append(ind + asigna(f"num(sigmoid_d(as_num({operand_c(a[1])})))"))
        elif op == 71:  # relu
            need(2, "71 vX a")
            out.append(ind + f"{{ double _x = as_num({operand_c(a[1])}); val_assign(&{a[0]}, num(_x > 0 ? _x : 0)); }}")
        elif op == 72:  # tanh
            need(2, "72 vX a")
            out.append(ind + asigna(f"num(tanh(as_num({operand_c(a[1])})))"))
        elif op == 73:  # producto punto
            need(3, "73 vX listaA listaB")
            out.append(ind + asigna(f"ai_dot({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 74:  # softmax
            need(2, "74 vX lista")
            out.append(ind + asigna(f"ai_softmax({operand_c(a[1])})"))
        elif op == 75:  # argmax
            need(2, "75 vX lista")
            out.append(ind + asigna(f"ai_argmax({operand_c(a[1])})"))
        elif op == 76:  # promedio
            need(2, "76 vX lista")
            out.append(ind + asigna(f"ai_mean({operand_c(a[1])})"))
        elif op == 77:  # desviacion estandar
            need(2, "77 vX lista")
            out.append(ind + asigna(f"ai_std({operand_c(a[1])})"))
        elif op == 78:  # normalizar lista
            need(2, "78 vX lista")
            out.append(ind + asigna(f"ai_normalize({operand_c(a[1])})"))
        elif op == 79:  # ordenar lista
            need(2, "79 vX lista")
            out.append(ind + asigna(f"ai_sort({operand_c(a[1])})"))
        elif op == 80:  # mezclar lista
            need(2, "80 vX lista")
            out.append(ind + asigna(f"ai_shuffle({operand_c(a[1])})"))
        elif op == 81:  # neurona: sigmoide(pesos.entradas + sesgo)
            need(4, "81 vX pesos entradas sesgo")
            out.append(ind + asigna(f"ai_neuron({operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])})"))
        elif op == 82:  # matriz x vector
            need(3, "82 vX matriz vector")
            out.append(ind + asigna(f"ai_matvec({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 83:  # error cuadratico medio
            need(3, "83 vX listaA listaB")
            out.append(ind + asigna(f"ai_mse({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 90:  # crear arreglo compacto de ceros
            need(2, "90 vX tamano")
            out.append(ind + f"farr_create(&{a[0]}, {operand_c(a[1])});")
        elif op == 91:  # arreglo[indice] = valor
            need(3, "91 vX indice valor")
            out.append(ind + f"farr_set(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 92:  # vX = arreglo[indice]
            need(3, "92 vX arreglo indice")
            out.append(ind + asigna(f"farr_get({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 93:  # largo del arreglo compacto
            need(2, "93 vX arreglo")
            out.append(ind + f"farr_check({operand_c(a[1])}, 93); "
                             f"val_assign(&{a[0]}, num((double){operand_c(a[1])}.flen));")
        elif op == 94:  # llenar con aleatorios entre min y max
            need(3, "94 vX minimo maximo")
            out.append(ind + f"farr_fill_random(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 95:  # matriz compacta x vector
            need(5, "95 vX matriz filas columnas vector")
            out.append(ind + f"farr_matvec(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])});")
        elif op == 96:  # ReLU de todo el arreglo compacto
            need(2, "96 vX arreglo")
            out.append(ind + f"farr_relu(&{a[0]}, {operand_c(a[1])});")
        elif op == 97:  # arreglo compacto -> lista
            need(2, "97 vX arreglo")
            out.append(ind + asigna(f"farr_to_list({operand_c(a[1])})"))
        elif op == 98:  # lista -> arreglo compacto
            need(2, "98 vX lista")
            out.append(ind + f"farr_from_list(&{a[0]}, {operand_c(a[1])});")
        elif op == 99:  # llenar todo el arreglo con un valor
            need(2, "99 vX valor")
            out.append(ind + f"farr_fill(&{a[0]}, {operand_c(a[1])});")
        elif op == 100:  # normalizar texto: minusculas, sin acentos ni signos
            need(2, "100 vX texto")
            out.append(ind + asigna(f"txt_normalize({operand_c(a[1])})"))
        elif op == 101:  # 1 si el texto contiene la subcadena
            need(3, "101 vX texto subcadena")
            out.append(ind + asigna(f"txt_contains({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 102:  # gradiente: matriz -= tasa * delta x vector
            need(6, "102 matriz filas columnas delta vector tasa")
            out.append(ind + f"farr_sgd_outer(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])}, {operand_c(a[5])});")
        elif op == 103:  # matriz transpuesta x delta
            need(5, "103 vX matriz filas columnas delta")
            out.append(ind + f"farr_matvec_t(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])});")
        elif op == 104:  # sumar otro vector al arreglo, en el mismo arreglo
            need(2, "104 vX otroVector")
            out.append(ind + f"farr_add_inplace(&{a[0]}, {operand_c(a[1])});")
        elif op == 105:  # gradiente de sesgos: sesgos -= tasa * delta
            need(3, "105 sesgos delta tasa")
            out.append(ind + f"farr_sgd_bias(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 106:  # arreglo compacto desde texto "1.5,-0.3,2"
            need(2, '106 vX "1.5,-0.3,2"')
            out.append(ind + f"farr_from_text(&{a[0]}, {operand_c(a[1])});")
        elif op == 107:  # guardar arreglo compacto en archivo
            need(2, '107 arreglo "archivo"')
            out.append(ind + f"farr_save({operand_c(a[0])}, {operand_c(a[1])});")
        elif op == 108:  # cargar arreglo compacto de archivo
            need(2, '108 vX "archivo"')
            out.append(ind + f"farr_load(&{a[0]}, {operand_c(a[1])});")
        elif op == 109:  # buscar una cuenta en el texto -> lista de pedazos
            need(2, "109 vX texto")
            out.append(ind + asigna(f"txt_cuenta({operand_c(a[1])})"))
        elif op == 110:  # leer archivo de texto
            need(2, '110 vX "archivo"')
            out.append(ind + asigna(f"file_read({operand_c(a[1])})"))
        elif op == 111:  # escribir archivo de texto (sobrescribe)
            need(2, '111 "archivo" texto')
            out.append(ind + f"file_write({operand_c(a[0])}, {operand_c(a[1])});")
        elif op == 112:  # existe el archivo?
            need(2, '112 vX "archivo"')
            out.append(ind + asigna(f"file_exists({operand_c(a[1])})"))
        elif op == 113:  # descargar URL (GET http/https) como texto
            need(2, '113 vX "https://..."')
            out.append(ind + asigna(f"net_get({operand_c(a[1])})"))
        elif op == 114:  # paso Adam sobre matriz compacta
            need(9, "114 matriz filas columnas delta vector tasa m v paso")
            out.append(ind + f"farr_adam_outer(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])}, {operand_c(a[5])}, "
                             f"&{a[6]}, &{a[7]}, {operand_c(a[8])});")
        elif op == 115:  # paso Adam sobre sesgos
            need(6, "115 sesgos delta tasa m v paso")
            out.append(ind + f"farr_adam_bias(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"&{a[3]}, &{a[4]}, {operand_c(a[5])});")
        elif op == 116:  # mascara ReLU del delta, en el lugar
            need(2, "116 delta activaciones")
            out.append(ind + f"farr_relu_mask(&{a[0]}, {operand_c(a[1])});")
        elif op == 117:  # liberar memoria de la variable
            need(1, "117 vX")
            out.append(ind + f"val_free(&{a[0]});")
        elif op == 118:  # pedazo de arreglo compacto
            need(4, "118 vX arreglo desde tamano")
            out.append(ind + f"farr_slice(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])});")
        elif op == 120:  # crear diccionario vacio
            need(1, "120 vX")
            out.append(ind + asigna(f"dict_create()"))
        elif op == 121:  # diccionario["clave"] = valor
            need(3, '121 vX "clave" valor')
            out.append(ind + f"{{ Value _tmp = {operand_c(a[2])}; "
                             f"dict_set({a[0]}, {operand_c(a[1])}, _tmp);"
                             f"{suelta_temporal(a[2], '_tmp')} }}")
        elif op == 122:  # vX = diccionario["clave"] (error si no existe)
            need(3, '122 vX diccionario "clave"')
            out.append(ind + asigna(f"dict_get({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 123:  # existe la clave?
            need(3, '123 vX diccionario "clave"')
            out.append(ind + asigna(f"dict_has({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 124:  # borrar clave (error si no existe)
            need(2, '124 vX "clave"')
            out.append(ind + f"dict_del({a[0]}, {operand_c(a[1])});")
        elif op == 125:  # cuantas claves tiene
            need(2, "125 vX diccionario")
            out.append(ind + asigna(f"num(dict_check({operand_c(a[1])}, 125)->len)"))
        elif op == 126:  # lista de claves
            need(2, "126 vX diccionario")
            out.append(ind + asigna(f"dict_keys({operand_c(a[1])})"))
        elif op == 127:  # vX = diccionario["clave"] o valor por defecto
            need(4, '127 vX diccionario "clave" defecto')
            out.append(ind + asigna(f"dict_get_def({operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])})"))
        elif op == 130:  # definir clase
            need(2, '130 vX "Nombre"')
            out.append(ind + asigna(f"clase_define({operand_c(a[1])})"))
        elif op == 131:  # agregar campo a la clase
            need(2, '131 vClase "campo"')
            out.append(ind + f"clase_campo({a[0]}, {operand_c(a[1])});")
        elif op == 132:  # agregar metodo: nombre -> numero de funcion
            need(3, '132 vClase "metodo" numeroFuncion')
            out.append(ind + f"clase_metodo({a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 133:  # crear objeto (llama al metodo "crear" si existe)
            need(2, "133 vX vClase [argumentos para crear]")
            args = ", ".join(operand_c(t) for t in a[2:])
            decl = f"Value _args[] = {{{args}}};" if args else "Value _args[1];"
            out.append(ind + f"{{ val_assign(&{a[0]}, objeto_create({operand_c(a[1])})); {decl} "
                             f"objeto_crear_si_hay({a[0]}, _args, {len(a) - 2}); }}")
        elif op == 134:  # vX = objeto.campo (error si no existe)
            need(3, '134 vX objeto "campo"')
            out.append(ind + asigna(f"objeto_get({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 135:  # objeto.campo = valor
            need(3, '135 objeto "campo" valor')
            out.append(ind + f"{{ Value _tmp = {operand_c(a[2])}; "
                             f"objeto_set({a[0]}, {operand_c(a[1])}, _tmp);"
                             f"{suelta_temporal(a[2], '_tmp')} }}")
        elif op == 136:  # vX = objeto.metodo(argumentos...)
            need(3, '136 vX objeto "metodo" [argumentos...]')
            args = ", ".join(operand_c(t) for t in a[3:])
            decl = f"Value _args[] = {{{args}}};" if args else "Value _args[1];"
            out.append(ind + f"{{ {decl} val_assign(&{a[0]}, objeto_call({operand_c(a[1])}, "
                             f"{operand_c(a[2])}, _args, {len(a) - 3})); }}")
        elif op == 137:  # herencia: vHija hereda de vPadre
            need(2, "137 vHija vPadre")
            out.append(ind + f"clase_hereda({a[0]}, {operand_c(a[1])});")
        elif op == 138:  # el objeto es de esa clase (o hija de ella)?
            need(3, '138 vX objeto "Clase"')
            out.append(ind + asigna(f"objeto_es({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 139:  # nombre de la clase del objeto
            need(2, "139 vX objeto")
            out.append(ind + asigna(f"objeto_clase({operand_c(a[1])})"))
        elif op == 140:  # intentar: bloque que puede fallar sin tumbar el programa
            _contador_try[0] += 1
            marco = f"_exc{_contador_try[0]}"
            out.append(ind + "{")
            out.append(ind + f"    ExcFrame {marco}; {marco}.prev = exc_top; {marco}.call_depth = num_call_depth; exc_top = &{marco};")
            out.append(ind + f"    if (setjmp({marco}.buf) == 0) {{")
            stack.append(('try', (marco, False)))
        elif op == 141:  # atrapar: 141 vError (vError = mensaje del error)
            if not stack or stack[-1][0] != 'try' or stack[-1][1][1]:
                raise SyntaxError("141 (atrapar) sin un 140 (intentar) abierto")
            marco = stack[-1][1][0]
            stack[-1] = ('try', (marco, True))
            out.append(ind + f"exc_top = {marco}.prev;")
            out.append("    " * len(stack) + "} else {")
            out.append(ind + f"exc_top = {marco}.prev; num_call_depth = {marco}.call_depth;")
            if a:
                if not is_var(a[0]):
                    raise SyntaxError("141 guarda el mensaje de error en una variable: 141 vError")
                out.append(ind + asigna(f"txt(exc_msg)"))
        elif op == 142:  # lanzar un error propio
            need(1, '142 "mensaje"')
            out.append(ind + f"throw_val({operand_c(a[0])});")
        elif op == 143:  # relanzar el ultimo error atrapado
            out.append(ind + "num_throw(exc_msg);")
        elif op == 150:  # importar modulo (ya resuelto al leer el programa)
            out.append(ind + f"{a[0]}();")
        elif op == 160:  # fractal Mandelbrot: 160 iteraciones paleta
            need(2, "160 iteraciones paleta")
            out.append(ind + f"gfx_fractal({operand_c(a[0])}, {operand_c(a[1])}, 0, 0, 0);")
        elif op == 161:  # fractal Julia: 161 iteraciones paleta parteReal parteImag
            need(4, "161 iteraciones paleta parteReal parteImaginaria")
            out.append(ind + f"gfx_fractal({operand_c(a[0])}, {operand_c(a[1])}, 1, "
                             f"as_num({operand_c(a[2])}), as_num({operand_c(a[3])}));")
        elif op == 162:  # relleno por inundacion con el color actual
            need(2, "162 x y")
            out.append(ind + f"gfx_flood({operand_c(a[0])}, {operand_c(a[1])});")
        elif op == 163:  # degradado lineal en todo el lienzo
            need(10, "163 x1 y1 x2 y2 r1 g1 b1 r2 g2 b2")
            args = ", ".join(operand_c(t) for t in a)
            out.append(ind + f"{{ Value _a[] = {{{args}}}; gfx_grad_lineal(_a); }}")
        elif op == 164:  # degradado radial en todo el lienzo
            need(9, "164 cx cy radio r1 g1 b1 r2 g2 b2")
            args = ", ".join(operand_c(t) for t in a)
            out.append(ind + f"{{ Value _a[] = {{{args}}}; gfx_grad_radial(_a); }}")
        elif op == 165:  # voltear lienzo: 0 horizontal, 1 vertical, 2 ambos
            need(1, "165 modo")
            out.append(ind + f"gfx_voltear({operand_c(a[0])});")
        elif op == 166:  # rotar lienzo 90 grados: 1 horario, -1 antihorario
            need(1, "166 sentido")
            out.append(ind + f"gfx_rotar({operand_c(a[0])});")
        elif op == 167:  # desenfoque de caja
            need(1, "167 radio")
            out.append(ind + f"gfx_desenfoque({operand_c(a[0])});")
        elif op == 170:  # matmul compacto: A(mxk) x B(kxn) -> vX(mxn)
            need(6, "170 vX A m k B n")
            out.append(ind + f"farr_matmul(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])}, {operand_c(a[5])});")
        elif op == 171:  # convolucion 1D valida
            need(3, "171 vX datos kernel")
            out.append(ind + f"farr_conv1d(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 172:  # convolucion 2D valida, kernel cuadrado
            need(6, "172 vX datos alto ancho kernel k")
            out.append(ind + f"farr_conv2d(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])}, {operand_c(a[5])});")
        elif op == 173:  # pooling 2D sin traslape: modo 0 maximo, 1 promedio
            need(6, "173 vX datos alto ancho tamano modo")
            out.append(ind + f"farr_pool2d(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, "
                             f"{operand_c(a[3])}, {operand_c(a[4])}, {operand_c(a[5])});")
        elif op == 174:  # perdida cross-entropy
            need(3, "174 vX prediccion objetivo")
            out.append(ind + asigna(f"loss_cross_entropy({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 175:  # perdida MSE compacta
            need(3, "175 vX a b")
            out.append(ind + asigna(f"loss_mse_compacto({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 180:  # paso de particulas en el lugar
            need(7, "180 vX dt gravedad friccion rebote ancho alto")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"{{ Value _a[] = {{{args}}}; sim_particulas(&{a[0]}, _a); }}")
        elif op == 181:  # Juego de la Vida en el lugar
            need(4, "181 vX ancho alto generaciones")
            out.append(ind + f"sim_vida(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])});")
        elif op == 182:  # automata celular elemental 1D en el lugar
            need(3, "182 vX regla generaciones")
            out.append(ind + f"sim_regla(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 183:  # magnitudes FFT
            need(2, "183 vX arreglo")
            out.append(ind + f"sim_fft(&{a[0]}, {operand_c(a[1])});")
        elif op == 184:  # evaluar expresion matematica de texto
            need(2, '184 vX "2+3*4"')
            out.append(ind + asigna(f"expr_eval({operand_c(a[1])})"))
        elif op == 185:  # suma de todo el arreglo compacto
            need(2, "185 vX arreglo")
            out.append(ind + asigna(f"farr_suma({operand_c(a[1])})"))
        elif op == 190:  # SHA-256 de texto, en hex
            need(2, "190 vX texto")
            out.append(ind + asigna(f"crypto_sha256({operand_c(a[1])})"))
        elif op == 191:  # SHA-256 de archivo, en hex
            need(2, '191 vX "archivo"')
            out.append(ind + asigna(f"crypto_sha256_file({operand_c(a[1])})"))
        elif op == 192:  # HMAC-SHA256 texto + clave, en hex
            need(3, "192 vX texto clave")
            out.append(ind + asigna(f"crypto_hmac({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 193:  # aleatorios seguros en hex
            need(2, "193 vX bytes")
            out.append(ind + asigna(f"crypto_random_hex({operand_c(a[1])})"))
        elif op == 194:  # cifrar texto con contrasena (AES-256-GCM)
            need(3, "194 vX texto contrasena")
            out.append(ind + asigna(f"crypto_encrypt({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 195:  # descifrar (error atrapable si la contrasena es mala)
            need(3, "195 vX cifrado contrasena")
            out.append(ind + asigna(f"crypto_decrypt({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 196:  # comparacion en tiempo constante
            need(3, "196 vX a b")
            out.append(ind + asigna(f"crypto_compare({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 197:  # borrado seguro de la variable
            need(1, "197 vX")
            out.append(ind + f"val_wipe_free(&{a[0]});")
        elif op == 198:  # derivar clave PBKDF2, en hex
            need(3, "198 vX contrasena saltHex")
            out.append(ind + asigna(f"crypto_derive_hex({operand_c(a[1])}, {operand_c(a[2])})"))
        elif op == 199:  # SHA-512 de texto, en hex
            need(2, "199 vX texto")
            out.append(ind + asigna(f"crypto_sha512({operand_c(a[1])})"))
        elif op == 200:  # buffer de silencio: segundos, sample rate, canales
            need(4, "200 vX segundos sampleRate canales")
            out.append(ind + f"aud_silencio(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])}, {operand_c(a[3])});")
        elif op == 201:  # oscilador: tipo, frecuencia, segundos, amplitud, sr, canales
            need(7, "201 vX tipo frecuencia segundos amplitud sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_oscilador(&{a[0]}, {args});")
        elif op == 202:  # nota MIDI o nombre -> frecuencia en Hz
            need(2, '202 vX nota')
            out.append(ind + asigna(f"aud_nota({operand_c(a[1])})"))
        elif op == 203:  # envolvente ADSR
            need(8, "203 vX buffer ataque caida sostenido liberacion sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_adsr(&{a[0]}, {args});")
        elif op == 204:  # fade de entrada/salida
            need(6, "204 vX buffer fadeEntrada fadeSalida sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_fade(&{a[0]}, {args});")
        elif op == 205:  # mezclar fuente en el destino, en el lugar
            need(6, "205 vDestino fuente ganancia inicioSegundos sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_mezclar(&{a[0]}, {args});")
        elif op == 206:  # ganancia
            need(3, "206 vX buffer ganancia")
            out.append(ind + f"aud_ganancia(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 207:  # normalizar al pico objetivo
            need(3, "207 vX buffer picoObjetivo")
            out.append(ind + f"aud_normalizar(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 208:  # filtro paso bajo
            need(5, "208 vX buffer corteHz sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_filtro(&{a[0]}, {args}, 0, 208);")
        elif op == 209:  # filtro paso alto
            need(5, "209 vX buffer corteHz sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_filtro(&{a[0]}, {args}, 1, 209);")
        elif op == 210:  # delay / eco
            need(7, "210 vX buffer tiempoSegundos retroalimentacion mezcla sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_delay(&{a[0]}, {args});")
        elif op == 211:  # reverb Schroeder
            need(6, "211 vX buffer mezcla tamano sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_reverb(&{a[0]}, {args});")
        elif op == 212:  # distorsion / saturacion suave
            need(4, "212 vX buffer drive mezcla")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_distorsion(&{a[0]}, {args});")
        elif op == 213:  # tremolo
            need(7, "213 vX buffer velocidadHz profundidad mezcla sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_tremolo(&{a[0]}, {args});")
        elif op == 214:  # flanger
            need(7, "214 vX buffer velocidadHz profundidadMs mezcla sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_flanger(&{a[0]}, {args});")
        elif op == 215:  # texturizador: tremolo + flanger + saturacion
            need(7, "215 vX buffer velocidadHz profundidad mezcla sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_texturizador(&{a[0]}, {args});")
        elif op == 216:  # guardar WAV 16-bit
            need(4, '216 "archivo.wav" buffer sampleRate canales')
            args = ", ".join(operand_c(t) for t in a)
            out.append(ind + f"aud_guardar_wav({args});")
        elif op == 217:  # leer WAV a buffer
            need(2, '217 vX "archivo.wav"')
            out.append(ind + f"aud_leer_wav(&{a[0]}, {operand_c(a[1])});")
        elif op == 218:  # info WAV: [sampleRate, canales, frames, segundos]
            need(2, '218 vX "archivo.wav"')
            out.append(ind + asigna(f"aud_info_wav({operand_c(a[1])})"))
        elif op == 219:  # pico maximo del buffer
            need(2, "219 vX buffer")
            out.append(ind + asigna(f"aud_pico({operand_c(a[1])})"))
        elif op == 220:  # RMS del buffer
            need(2, "220 vX buffer")
            out.append(ind + asigna(f"aud_rms({operand_c(a[1])})"))
        elif op == 221:  # duracion en segundos
            need(4, "221 vX buffer sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + asigna(f"aud_duracion({args})"))
        elif op == 222:  # frecuencia dominante via FFT
            need(4, "222 vX buffer sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + asigna(f"aud_dominante({args})"))
        elif op == 223:  # recortar un pedazo del buffer
            need(6, "223 vX buffer inicioSegundos duracionSegundos sampleRate canales")
            args = ", ".join(operand_c(t) for t in a[1:])
            out.append(ind + f"aud_recortar(&{a[0]}, {args});")
        elif op == 224:  # concatenar dos buffers
            need(3, "224 vX bufferA bufferB")
            out.append(ind + f"aud_concatenar(&{a[0]}, {operand_c(a[1])}, {operand_c(a[2])});")
        elif op == 230:  # hora actual: segundos desde 1970, con decimales
            need(1, "230 vX")
            out.append(ind + asigna("tiempo_ahora()"))
        elif op == 231:  # fecha legible local; sin timestamp, la de ahora
            need(1, "231 vX [timestamp]")
            if len(a) >= 2:
                out.append(ind + asigna(f"tiempo_texto({operand_c(a[1])}, 1)"))
            else:
                out.append(ind + asigna("tiempo_texto(num(0), 0)"))
        elif op == 232:  # dormir / esperar segundos
            need(1, "232 segundos")
            out.append(ind + f"tiempo_dormir({operand_c(a[0])});")
        elif op == 233:  # reloj monotono para medir duraciones
            need(1, "233 vX")
            out.append(ind + asigna("tiempo_reloj()"))
        elif op == 240:  # texto JSON -> diccionario/lista/valor NUM
            need(2, "240 vX textoJSON")
            out.append(ind + asigna(f"json_leer({operand_c(a[1])})"))
        elif op == 241:  # valor NUM -> texto JSON
            need(2, "241 vX valor")
            out.append(ind + asigna(f"json_escribir({operand_c(a[1])})"))
        else:
            raise SyntaxError(f"Comando desconocido: {op}")
    if stack:
        raise SyntaxError("Falta 19 para cerrar un bloque (17, 20, 21 o 140)")
    return out


def compile_to_c(source, base_dir='.', self_path=None):
    """Devuelve (codigo_c, usa_red)."""
    main, functions, state = parse_program(source, base_dir, self_path)
    parts = [RUNTIME]
    # prototipos de funciones
    for fnum, (params, _) in sorted(functions.items()):
        sig = ", ".join(f"Value {par}" for par in params) or "void"
        parts.append(f"static Value func_{fnum}({sig});")
    # llamada dinamica por numero (para metodos de clase, comando 136)
    parts.append("static Value call_func_num(int numero, Value *args, int nargs) {")
    parts.append("    switch (numero) {")
    for fnum, (params, _) in sorted(functions.items()):
        llamada = ", ".join(f"args[{i}]" for i in range(len(params)))
        parts.append(f"    case {fnum}:")
        parts.append(f"        if (nargs != {len(params)}) num_throwf("
                     f"\"la funcion %d espera {len(params)} argumentos y recibio %d"
                     f" (revisa el metodo y el comando 136)\", numero, nargs);")
        parts.append(f"        return func_{fnum}({llamada});")
    parts.append("    default:")
    parts.append('        num_throwf("no existe la funcion %d (revisa el numero '
                 'registrado con el comando 132)", numero);')
    parts.append("        return num(0);")
    parts.append("    }")
    parts.append("}")
    # funciones
    for fnum, (params, lines) in sorted(functions.items()):
        sig = ", ".join(f"Value {par}" for par in params) or "void"
        locales = collect_vars(lines, params)
        parts.append(f"static Value func_{fnum}({sig}) {{")
        parts.append("    if (++num_call_depth > NUM_MAX_CALL_DEPTH) {")
        parts.append("        num_call_depth--;")
        parts.append('        num_throw("demasiadas llamadas anidadas o recursion '
                     'infinita (limite de 100000 funciones anidadas, lo que aguanta la pila)");')
        parts.append("    }")
        parts.append("    ExcFrame *_exc_save = exc_top;")
        for par in params:
            parts.append(f"    {par} = val_retain({par});")
        for v in locales:
            if v not in params:
                parts.append(f"    Value {v} = num(0);")
        parts.extend(gen_lines(lines, in_function=True, locales=locales))
        parts.append("    exc_top = _exc_save;")
        parts.append("    num_call_depth--;")
        for v in locales:
            parts.append(f"    val_release({v});")
        parts.append("    return num(0);")
        parts.append("}")
    # modulos importados: su codigo principal corre una sola vez
    for init, lines in state['inits']:
        parts.append(f"static void {init}(void) {{")
        parts.append("    static int hecho = 0;")
        parts.append("    if (hecho) return;")
        parts.append("    hecho = 1;")
        parts.append("    ExcFrame *_exc_save = exc_top;")
        locales_mod = collect_vars(lines)
        for v in locales_mod:
            parts.append(f"    Value {v} = num(0);")
        # 0 dentro de un modulo = terminar ese modulo, no el programa
        cuerpo = gen_lines(lines, in_function=True, locales=locales_mod)
        cuerpo = [c.replace("num_call_depth--; ", "")
                  .replace("return num(0);", "return;") for c in cuerpo]
        parts.extend(cuerpo)
        parts.append("    exc_top = _exc_save;")
        for v in locales_mod:
            parts.append(f"    val_release({v});")
        parts.append("}")
    # main
    parts.append("static int num_main_real(void) {")
    parts.append("    ExcFrame *_exc_save = exc_top;")
    for v in collect_vars(main):
        parts.append(f"    Value {v} = num(0);")
    parts.extend(gen_lines(main, in_function=False, locales=collect_vars(main)))
    for v in collect_vars(main):
        parts.append(f"    val_release({v});")
    parts.append("    (void)_exc_save;")
    parts.append("    return 0;")
    parts.append("}")
    # main: corre el programa en un hilo con pila de 1 GB para que la
    # recursion profunda y los anidamientos grandes no truenen la pila
    # normal de 8 MB; si no se puede, corre directo como antes.
    parts.append("static void *num_hilo_main(void *arg) {")
    parts.append("    (void)arg;")
    parts.append("    return (void *)(long)num_main_real();")
    parts.append("}")
    parts.append("int main(void) {")
    parts.append("    pthread_t hilo; pthread_attr_t attr;")
    parts.append("    if (pthread_attr_init(&attr) == 0 &&")
    parts.append("        pthread_attr_setstacksize(&attr, (size_t)1 << 30) == 0 &&")
    parts.append("        pthread_create(&hilo, &attr, num_hilo_main, NULL) == 0) {")
    parts.append("        void *res = NULL;")
    parts.append("        pthread_join(hilo, &res);")
    parts.append("        pthread_attr_destroy(&attr);")
    parts.append("        return (int)(long)res;")
    parts.append("    }")
    parts.append("    return num_main_real();")
    parts.append("}")
    return "\n".join(parts) + "\n", state['usa_red']


def _profundidad_bloques(lineas):
    """Cuantos bloques quedan abiertos (17/20/21/140/22 menos 19/24)."""
    profundidad = 0
    for linea in lineas:
        limpia = linea.strip()
        if not limpia or limpia.startswith('#'):
            continue
        toks = tokenize(limpia)
        if not toks:
            continue
        if toks[0] in ('17', '20', '21', '140', '22'):
            profundidad += 1
        elif toks[0] in ('19', '24'):
            profundidad -= 1
    return profundidad


def repl(rapido=False):
    """Modo interactivo: escribes comandos NUM linea por linea.

    Por detras recompila y corre todo lo escrito hasta ahora en cada
    paso y solo muestra la salida nueva; asi las variables, funciones
    e imports persisten entre lineas. Limites honestos: los efectos
    (escribir archivos, descargar, dormir) se repiten en cada paso,
    leer del teclado (9/10) no funciona aqui (da 0/texto vacio), cada
    paso no tiene limite de tiempo y una linea que falla no se guarda.
    Con tuberias no imprime letrero ni prompt: solo la salida.
    """
    terminal = sys.stdin.isatty()
    if terminal:
        print("NUM interactivo: escribe comandos, uno por linea "
              "(ej. 3 v1 20 22, luego 1 v1).")
        print("Las variables persisten. Bloques y funciones se escriben "
              "completos (cierran con 19/24). salir o 0 para terminar.")
    historia = []          # lineas aceptadas
    salida_previa = ""
    pendientes = []        # lineas del bloque que se esta escribiendo
    with tempfile.TemporaryDirectory() as td:
        c_path = os.path.join(td, 'interactivo.c')
        exe_path = os.path.join(td, 'interactivo')
        while True:
            if terminal:
                print('...> ' if pendientes else 'num> ', end='', flush=True)
            linea = sys.stdin.readline()
            if linea == '':  # fin de la entrada (Ctrl-D o tuberia cerrada)
                if terminal:
                    print()
                return 0
            linea = linea.rstrip('\n')
            if not pendientes and linea.strip() in ('salir', 'exit', 'quit', '0'):
                return 0
            pendientes.append(linea)
            if _profundidad_bloques(pendientes) > 0:
                continue
            candidata = historia + pendientes
            pendientes = []
            try:
                c_code, usa_red = compile_to_c(
                    '\n'.join(candidata) + '\n', os.getcwd(), None)
            except SyntaxError as e:
                print(f"Error: {e}")
                continue
            with open(c_path, 'w', encoding='utf-8') as f:
                f.write(c_code)
            gcc = ['gcc', '-O1', '-fopenmp', '-pthread', '-std=gnu11']
            if rapido:
                gcc += ['-march=native', '-ffast-math']
            if usa_red:
                gcc += ['-DNUM_RED']
            gcc += ['-o', exe_path, c_path, '-lm', '-lcrypto']
            if usa_red:
                gcc += ['-lssl']
            r = subprocess.run(gcc, capture_output=True, text=True)
            if r.returncode != 0:
                print("Error interno de compilacion:")
                print('\n'.join(r.stderr.splitlines()[:5]))
                continue
            corrida = subprocess.run(
                [exe_path], stdin=subprocess.DEVNULL,
                capture_output=True, text=True)
            nueva = (corrida.stdout[len(salida_previa):]
                     if corrida.stdout.startswith(salida_previa)
                     else corrida.stdout)
            if nueva:
                print(nueva, end='' if nueva.endswith('\n') else '\n')
            if corrida.returncode != 0:
                if corrida.stderr:
                    print(corrida.stderr, end=''
                          if corrida.stderr.endswith('\n') else '\n')
                print("(esa linea no se guardo; lo anterior sigue vivo)")
                continue
            historia = candidata
            salida_previa = corrida.stdout


def main(argv):
    rapido = '--rapido' in argv
    argv = [a for a in argv if a != '--rapido']
    if len(argv) < 2 or argv[1] in ('--interactivo', '-i'):
        return repl(rapido)
    src_path = argv[1]
    out_path = None
    if '-o' in argv:
        out_path = argv[argv.index('-o') + 1]
    if out_path is None:
        out_path = os.path.splitext(os.path.basename(src_path))[0]
    with open(src_path, encoding='utf-8') as f:
        source = f.read()
    try:
        c_code, usa_red = compile_to_c(
            source, os.path.dirname(os.path.abspath(src_path)), src_path)
    except SyntaxError as e:
        print(f"Error en el programa: {e}", file=sys.stderr)
        return 1
    with tempfile.NamedTemporaryFile('w', suffix='.c', delete=False) as tf:
        tf.write(c_code)
        c_path = tf.name
    try:
        gcc = ['gcc', '-O3', '-fopenmp', '-pthread', '-std=gnu11']
        if rapido:
            # Maxima velocidad: puede cambiar ultimos decimales (fast-math)
            gcc += ['-march=native', '-ffast-math']
        if usa_red:
            gcc += ['-DNUM_RED']
        gcc += ['-o', out_path, c_path, '-lm', '-lcrypto']
        if '-DNUM_RED' in gcc:
            gcc += ['-lssl']
        r = subprocess.run(gcc, capture_output=True, text=True)
        if r.returncode != 0:
            print("Error interno de compilacion:", file=sys.stderr)
            print(r.stderr, file=sys.stderr)
            return 1
    finally:
        os.unlink(c_path)
    print(f"Compilado: {out_path}")
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
